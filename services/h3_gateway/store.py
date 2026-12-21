"""Private PostgreSQL receipts and transactionally published objects."""

from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from src.core.h3_gateway_contract import (
    H3CancelResponse,
    H3Cost,
    H3CostStatus,
    H3Error,
    H3ErrorCode,
    H3GenerationStatus,
    H3Output,
    H3Phase,
    H3ReleaseStatus,
    H3TaskResponse,
    error_from_code,
    request_fingerprint,
    validate_idempotency_key,
    validate_tenant_scope,
)


class PostgresObjects:
    @staticmethod
    def put(db, task_id, kind, content):
        db.execute(
            "INSERT INTO gateway_objects VALUES (%s,%s,%s)", (task_id, kind, content)
        )

    @staticmethod
    def read(db, task_id, kind, proof):
        row = db.execute(
            "SELECT content FROM gateway_objects WHERE task_id=%s AND kind=%s",
            (task_id, kind),
        ).fetchone()
        if (
            not row
            or len(row["content"]) != proof.size_bytes
            or sha256(row["content"]).hexdigest() != proof.sha256
        ):
            raise error_from_code(H3ErrorCode.OUTPUT_VALIDATION_FAILED)
        return row["content"]


def event(db, task_id):
    db.execute(
        """INSERT INTO task_events(task_id,phase,generation_status,release_status,error_code,created_at)
                  SELECT gateway_task_id,phase,generation_status,release_status,error_code,clock_timestamp()
                  FROM generation_tasks WHERE gateway_task_id=%s""",
        (task_id,),
    )


def owned(db, binding, tenant, task_id, *, lock=False):
    row = db.execute(
        "SELECT * FROM generation_tasks WHERE tenant_id=%s AND gateway_task_id=%s"
        + (" FOR UPDATE" if lock else ""),
        (tenant, task_id),
    ).fetchone()
    if not row or bool(row["runtime_binding"]) != bool(binding):
        raise error_from_code(H3ErrorCode.TASK_NOT_FOUND)
    return row


def view(db, row):
    task_id = row["gateway_task_id"]
    request = row["normalized_request_json"]
    output = None
    if row["generation_status"] == "succeeded":
        proof = db.execute(
            "SELECT metadata,expires_at FROM task_outputs WHERE task_id=%s", (task_id,)
        ).fetchone()
        if not proof:
            raise error_from_code(H3ErrorCode.OUTPUT_FETCH_FAILED)
        output = H3Output.model_validate(
            {**proof["metadata"], "expires_at": proof["expires_at"].isoformat()}
        )
    code = row["error_code"]
    return H3TaskResponse(
        task_id=task_id,
        generation_status=H3GenerationStatus(row["generation_status"]),
        phase=H3Phase(row["phase"]),
        release_status=H3ReleaseStatus(row["release_status"]),
        lumenx_request_id=request["lumenx_request_id"],
        lumenx_attempt_id=request["lumenx_attempt_id"],
        output=output,
        error=H3Error(**error_from_code(code).as_dict()) if code else None,
        cost=H3Cost(status=H3CostStatus.UNKNOWN, currency="CNY", source="unknown"),
    )


def single_task_guard(db):
    return db.execute("""SELECT EXISTS (SELECT 1 FROM pg_index
        WHERE indexrelid=to_regclass('g4_one_live_task')
        AND indrelid='generation_tasks'::regclass AND indisvalid AND indisunique) AS installed""").fetchone()[
        "installed"
    ]


class Store:
    def __init__(self, dsn, *, profile=None):
        self.profile = profile
        self.binding = profile.binding if profile else {}
        self._dsn = dsn
        self.objects = PostgresObjects()

    def connect(self):
        return psycopg.connect(self._dsn, row_factory=dict_row, connect_timeout=5)

    def initialize(self):
        with self.connect() as db:
            db.execute(
                Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
            )

    def create(self, tenant, key, request, image):
        validate_tenant_scope(tenant)
        validate_idempotency_key(key)
        if (
            len(image) != request.reference_image.size_bytes
            or sha256(image).hexdigest() != request.reference_image.sha256
        ):
            raise error_from_code(H3ErrorCode.INVALID_MEDIA)
        if self.profile and (request.duration_sec != 5 or not request.generate_audio):
            raise error_from_code(H3ErrorCode.INVALID_REQUEST)
        fingerprint = request_fingerprint(request)
        task_id = "xgy_task_" + uuid4().hex
        with self.connect() as db:
            if self.profile and not single_task_guard(db):
                raise error_from_code(H3ErrorCode.PROVIDER_UNAVAILABLE)
            row = db.execute(
                """INSERT INTO generation_tasks
                (gateway_task_id, tenant_id, idempotency_key, request_fingerprint, normalized_request_json, runtime_binding)
                VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING *""",
                (
                    task_id,
                    tenant,
                    key,
                    fingerprint,
                    Jsonb(request.model_dump(mode="json")),
                    Jsonb(self.binding),
                ),
            ).fetchone()
            if row:
                self.objects.put(db, task_id, "input", image)
                event(db, task_id)
            else:
                row = db.execute(
                    "SELECT * FROM generation_tasks WHERE tenant_id=%s AND idempotency_key=%s",
                    (tenant, key),
                ).fetchone()
                if not row:
                    raise error_from_code(H3ErrorCode.TASK_STATE_CONFLICT)
                if (
                    row["request_fingerprint"] != fingerprint
                    or row["runtime_binding"] != self.binding
                ):
                    raise error_from_code(H3ErrorCode.IDEMPOTENCY_CONFLICT)
            return view(db, row)

    def get(self, tenant, task_id):
        with self.connect() as db:
            return view(db, owned(db, self.binding, tenant, task_id))

    def cancel(self, tenant, task_id):
        with self.connect() as db:
            row = owned(db, self.binding, tenant, task_id, lock=True)
            terminal = row["generation_status"] in (
                "failed",
                "cancelled",
                "succeeded",
                "uncertain",
            )
            if not terminal and not row["cancel_requested"]:
                if row["phase"] == "admission":
                    row = db.execute(
                        """UPDATE generation_tasks SET generation_status='cancelled',
                        cancel_requested=true, error_code='cancelled', phase='release_confirming',
                        release_status='released', released_at=now(), updated_at=now()
                        WHERE gateway_task_id=%s RETURNING *""",
                        (task_id,),
                    ).fetchone()
                else:
                    db.execute(
                        "UPDATE generation_tasks SET cancel_requested=true WHERE gateway_task_id=%s",
                        (task_id,),
                    )
                event(db, task_id)
            return H3CancelResponse(
                task_id=task_id,
                cancel_status="already_terminal" if terminal else "cancel_requested",
                generation_status=H3GenerationStatus(row["generation_status"]),
                release_status=H3ReleaseStatus(row["release_status"]),
            )

    def download(self, tenant, task_id):
        with self.connect() as db:
            task = view(db, owned(db, self.binding, tenant, task_id))
            if not task.output:
                raise error_from_code(H3ErrorCode.OUTPUT_FETCH_FAILED)
            if db.execute(
                "SELECT expires_at <= now() AS expired FROM task_outputs WHERE task_id=%s",
                (task_id,),
            ).fetchone()["expired"]:
                raise error_from_code(H3ErrorCode.OUTPUT_EXPIRED)
            return self.objects.read(db, task_id, "output", task.output)
