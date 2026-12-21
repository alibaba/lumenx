"""Advance one durable phase per claim, with fenced submit and release."""

import hashlib
import logging
import subprocess
import time
from pathlib import Path
from subprocess import SubprocessError
from tempfile import TemporaryDirectory

from psycopg import Error as DatabaseError
from psycopg import sql
from psycopg.types.json import Jsonb

from src.core.h3_gateway_contract import H3CreateRequest, H3Output
from src.utils.media_probe import probe_media_file

from .mocks import MockComfyUI, MockManagement
from .runtime import BootRejected, InferenceFailed, Management, Runtime
from .store import event, single_task_guard


def transition(db, task_id, phase, **changes):
    changes["phase"] = phase
    fields = [sql.SQL("{}=%s").format(sql.Identifier(key)) for key in changes]
    timestamps = {
        "instance_boot": "started_at",
        "inference": "inference_started_at",
        "output_persisted": "output_persisted_at",
        "release_requested": "release_started_at",
    }
    stamp = timestamps.get(phase)
    if changes.get("release_status") == "released":
        stamp = "released_at"
    if stamp:
        fields.append(
            sql.SQL("{}=COALESCE({},clock_timestamp())").format(
                sql.Identifier(stamp), sql.Identifier(stamp)
            )
        )
    db.execute(
        sql.SQL(
            "UPDATE generation_tasks SET {}, updated_at=clock_timestamp() WHERE gateway_task_id=%s"
        ).format(sql.SQL(", ").join(fields)),
        (*changes.values(), task_id),
    )
    event(db, task_id)
    if changes.get("release_status") == "unconfirmed":
        logging.getLogger(__name__).warning(
            "H3 manual review task=%s phase=%s code=%s",
            task_id,
            phase,
            changes.get("error_code"),
        )


class Worker:
    def __init__(self, store, *, management=None, comfy=None):
        self.store = store
        self.profile = store.profile
        if self.profile and (
            not isinstance(management, Management)
            or management.profile != self.profile
            or not isinstance(comfy, Runtime)
            or comfy.profile != self.profile.contract.profile
        ):
            raise ValueError("Matching runtime adapters required")
        if not self.profile and (
            isinstance(management, Management) or isinstance(comfy, Runtime)
        ):
            raise ValueError("Offline worker cannot use cloud adapters")
        self.management = management or MockManagement(store)
        self.comfy = comfy or MockComfyUI(store)

    def run_once(self):
        with self.store.connect() as db:
            if self.profile:
                if not single_task_guard(db):
                    raise RuntimeError("G4 database migration required")
                row = db.execute(
                    """SELECT *, now() AS observed_at FROM generation_tasks
                    WHERE runtime_binding=%s AND release_status NOT IN ('released','unconfirmed','failed')
                    AND (phase <> 'admission' OR NOT EXISTS (
                        SELECT 1 FROM instance_leases WHERE instance_id=%s AND released_at IS NULL))
                    ORDER BY updated_at,gateway_task_id LIMIT 1 FOR UPDATE SKIP LOCKED""",
                    (Jsonb(self.store.binding), self.profile.instance),
                ).fetchone()
            else:
                row = db.execute("""SELECT * FROM generation_tasks
                WHERE runtime_binding='{}' AND release_status NOT IN ('released','unconfirmed','failed')
                AND (phase <> 'admission' OR EXISTS (
                    SELECT 1 FROM mock_instances i WHERE status='shutdown' AND NOT EXISTS (
                      SELECT 1 FROM instance_leases l WHERE l.instance_id=i.instance_id AND released_at IS NULL)))
                ORDER BY updated_at, gateway_task_id LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
            if not row:
                return None
            task = row["gateway_task_id"]
            # A session lock spans the commit before each non-repeatable effect.
            # Closing the dedicated connection (including process death) drops it.
            if not db.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS locked", (task,)
            ).fetchone()["locked"]:
                return None
            self._advance(db, row)
            return task

    def _allocate(self, db, row):
        task = row["gateway_task_id"]
        name = self.profile.instance
        lease = db.execute(
            """INSERT INTO instance_leases(task_id,instance_id,tenant_id,last_observed_status)
            VALUES (%s,%s,%s,'reserved') ON CONFLICT DO NOTHING RETURNING task_id""",
            (task, name, row["tenant_id"]),
        ).fetchone()
        if not lease:
            return
        try:
            self.management.preflight()
        except (ValueError, RuntimeError, OSError):
            db.execute("DELETE FROM instance_leases WHERE task_id=%s", (task,))
            transition(
                db,
                task,
                "release_confirming",
                generation_status="failed",
                release_status="released",
                error_code="instance_unavailable",
            )
            return
        transition(
            db,
            task,
            "instance_boot",
            instance_id=name,
            generation_status="preparing",
            release_status="allocating",
        )
        db.commit()
        try:
            self.management.start()
        except BootRejected:
            try:
                confirmed = self.management.status(db, name) == "shutdown"
            except (ValueError, RuntimeError, OSError):
                confirmed = False
            if confirmed:
                db.execute(
                    """UPDATE instance_leases SET released_at=now(),
                              last_observed_status='shutdown', last_observed_at=now()
                       WHERE task_id=%s""",
                    (task,),
                )
                transition(
                    db,
                    task,
                    "release_confirming",
                    generation_status="failed",
                    release_status="released",
                    error_code="instance_unavailable",
                )
            return
        except (ValueError, RuntimeError, OSError):
            # Lost receipt or rejection. Only observe this instance from now on.
            return

    def _wait_for_runtime(self, db, row):
        task, name = row["gateway_task_id"], row["instance_id"]
        expired = (row["observed_at"] - row["started_at"]).total_seconds() >= 1800
        try:
            status = self.management.status(db, name)
        except (ValueError, RuntimeError, OSError):
            status = None
        if status == "wrong_hardware":
            self._release(
                db,
                task,
                name,
                generation_status="failed",
                error_code="instance_unavailable",
            )
        elif status == "running":
            if row["cancel_requested"]:
                self._release(
                    db,
                    task,
                    name,
                    generation_status="cancelled",
                    error_code="cancelled",
                )
            elif expired:
                self._release(
                    db,
                    task,
                    name,
                    generation_status="failed",
                    error_code="comfyui_not_ready",
                )
            elif self.comfy.ready():
                transition(
                    db,
                    task,
                    "instance_ready",
                    generation_status="running",
                    release_status="active",
                )
        elif expired:
            transition(
                db,
                task,
                "instance_boot",
                generation_status="uncertain",
                release_status="unconfirmed",
                error_code="instance_unavailable",
            )

    def _advance(self, db, row):
        task, phase = row["gateway_task_id"], row["phase"]
        instance = row["instance_id"]
        request = H3CreateRequest.model_validate(row["normalized_request_json"])
        if self.profile:
            if phase == "admission":
                return self._allocate(db, row)
            if (
                instance != self.profile.instance
                or not db.execute(
                    "SELECT 1 FROM instance_leases WHERE task_id=%s AND instance_id=%s AND released_at IS NULL",
                    (task, instance),
                ).fetchone()
            ):
                raise RuntimeError("Runtime lease mismatch")
            if phase == "instance_boot":
                return self._wait_for_runtime(db, row)
            if (
                phase == "inference"
                and (row["observed_at"] - row["inference_started_at"]).total_seconds()
                >= 3600
            ):
                return self._release(
                    db,
                    task,
                    instance,
                    generation_status="uncertain",
                    error_code="provider_query_unavailable",
                )
        if phase == "admission":
            try:
                with db.transaction():
                    name = self.management.boot(db, row)
            except (DatabaseError, ValueError, OSError, RuntimeError):
                # Mock boot and lease are rolled back together. No external instance exists.
                transition(
                    db,
                    task,
                    "release_confirming",
                    generation_status="failed",
                    release_status="released",
                    error_code="instance_unavailable",
                )
                return
            if name:
                transition(
                    db,
                    task,
                    "instance_boot",
                    generation_status="preparing",
                    release_status="allocating",
                    instance_id=name,
                )
        elif phase == "comfyui_submit":
            # A new owner can never tell whether /prompt reached the remote system.
            self._unknown_submit(db, task)
        elif phase == "release_requested":
            self._unknown_release(db, task)
        elif phase == "release_confirming":
            self._confirm(db, task, instance, row)
        elif phase == "output_persisted":
            self._release(db, task, instance)
        elif row["cancel_requested"] and not row["prompt_id"]:
            self._release(
                db,
                task,
                instance,
                generation_status="cancelled",
                error_code="cancelled",
            )
        elif phase == "instance_boot":
            try:
                running = self.management.status(db, instance) == "running"
            except (DatabaseError, ValueError, OSError, RuntimeError):
                running = False
            if not running:
                transition(
                    db,
                    task,
                    phase,
                    generation_status="uncertain",
                    release_status="unconfirmed",
                    error_code="instance_unavailable",
                )
                return
            transition(
                db,
                task,
                "instance_ready",
                generation_status="running",
                release_status="active",
            )
        elif phase == "instance_ready":
            try:
                self.store.objects.read(db, task, "input", request.reference_image)
            except (ValueError, OSError):
                self._release(
                    db,
                    task,
                    instance,
                    generation_status="failed",
                    error_code="invalid_media",
                )
                return
            transition(db, task, "input_upload")
        elif phase == "input_upload":
            payload = task
            if self.profile:
                try:
                    image = self.store.objects.read(
                        db, task, "input", request.reference_image
                    )
                    payload = self.comfy.upload(task, request, image)
                except (ValueError, RuntimeError, OSError):
                    return self._release(
                        db,
                        task,
                        instance,
                        generation_status="failed",
                        error_code="invalid_media",
                    )
            transition(db, task, "comfyui_submit")
            db.commit()
            try:
                prompt = self.comfy.submit(payload)
            except (DatabaseError, ValueError, OSError, RuntimeError):
                return self._unknown_submit(db, task)
            if prompt is None and self.profile:
                # Explicit ComfyUI 400 rejection, no accepted prompt.
                return self._release(
                    db,
                    task,
                    instance,
                    generation_status="failed",
                    error_code="provider_unavailable",
                )
            if not isinstance(prompt, str) or not prompt:
                return self._unknown_submit(db, task)
            transition(db, task, "inference", prompt_id=prompt)
        elif phase == "inference":
            try:
                ready = self.comfy.history(row["prompt_id"])
            except InferenceFailed:
                return self._release(
                    db,
                    task,
                    instance,
                    generation_status="failed",
                    error_code="provider_unavailable",
                )
            except (DatabaseError, ValueError, OSError, RuntimeError):
                transition(db, task, phase, error_code="provider_query_unavailable")
                return
            if ready and row["cancel_requested"]:
                self._release(
                    db,
                    task,
                    instance,
                    generation_status="cancelled",
                    error_code="cancelled",
                )
            elif ready:
                transition(db, task, "output_fetch", error_code=None)
        elif phase == "output_fetch":
            if row["cancel_requested"]:
                self._release(
                    db,
                    task,
                    instance,
                    generation_status="cancelled",
                    error_code="cancelled",
                )
                return
            try:
                # Savepoint rolls back partial object writes before failure cleanup.
                with db.transaction():
                    self._persist(db, task, row["prompt_id"], request)
            except (DatabaseError, ValueError, OSError, RuntimeError, SubprocessError):
                self._release(
                    db,
                    task,
                    instance,
                    generation_status="failed",
                    error_code="output_validation_failed",
                )
                return
            transition(
                db,
                task,
                "output_persisted",
                generation_status="succeeded",
                release_status="releasing",
            )

    def _persist(self, db, task, prompt, request):
        with TemporaryDirectory(prefix="h3-gateway-") as directory:
            path = Path(directory) / "output.mp4"
            self.comfy.fetch(prompt, request, path)
            if (
                path.is_symlink()
                or not path.is_file()
                or not 0 < path.stat().st_size <= 256 * 1024 * 1024
            ):
                raise ValueError("Invalid output")
            content = path.read_bytes()
            info = probe_media_file(
                path, "video", expected_audio=request.generate_audio
            )
            if (
                content[4:8] != b"ftyp"
                or "mp4" not in info.format_names
                or (info.width, info.height) != (1344, 768)
                or abs((info.stream_duration or info.duration) - request.duration_sec)
                > 0.25
            ):
                raise ValueError("Invalid output metadata")
            if self.profile:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-nostdin",
                        "-v",
                        "error",
                        "-xerror",
                        "-f",
                        "mov",
                        "-protocol_whitelist",
                        "file",
                        "-format_whitelist",
                        "mov,mp4,m4a,3gp,3g2,mj2",
                        "-i",
                        str(path),
                        "-map",
                        "0:v:0",
                        "-map",
                        "0:a:0",
                        "-f",
                        "null",
                        "-",
                    ],
                    check=True,
                    timeout=90,
                    capture_output=True,
                )
        proof = H3Output(
            output_id="output_" + task,
            mime_type="video/mp4",
            sha256=hashlib.sha256(content).hexdigest(),
            size_bytes=len(content),
            width=info.width,
            height=info.height,
            duration_sec=request.duration_sec,
            has_audio=request.generate_audio,
        )
        self.store.objects.put(db, task, "output", content)
        self.store.objects.read(db, task, "output", proof)
        db.execute(
            "INSERT INTO task_outputs(task_id,metadata) VALUES (%s,%s)",
            (task, Jsonb(proof.model_dump())),
        )

    def _release(self, db, task, instance, **changes):
        transition(db, task, "release_requested", release_status="releasing", **changes)
        db.commit()
        try:
            self.management.release(instance)
        except (DatabaseError, ValueError, OSError, RuntimeError):
            self._unknown_release(db, task)
            return
        transition(db, task, "release_confirming")

    def _confirm(self, db, task, instance, row):
        try:
            confirmed = self.management.status(db, instance) == "shutdown"
        except (DatabaseError, ValueError, OSError, RuntimeError):
            confirmed = False
        if not confirmed:
            if (
                self.profile
                and (row["observed_at"] - row["release_started_at"]).total_seconds()
                < 180
            ):
                return
            self._unknown_release(db, task)
            return
        db.execute(
            """UPDATE instance_leases SET released_at=now(),last_observed_status='shutdown',
                      last_observed_at=now() WHERE task_id=%s""",
            (task,),
        )
        transition(db, task, "release_confirming", release_status="released")

    @staticmethod
    def _unknown_submit(db, task):
        transition(
            db,
            task,
            "comfyui_submit",
            generation_status="uncertain",
            release_status="unconfirmed",
            error_code="provider_submit_unknown",
        )

    @staticmethod
    def _unknown_release(db, task):
        transition(
            db,
            task,
            "release_confirming",
            release_status="unconfirmed",
            error_code="release_unconfirmed",
        )

    def run(self):
        while True:
            task = self.run_once()
            time.sleep(5 if self.profile else (0.1 if task else 0.5))
