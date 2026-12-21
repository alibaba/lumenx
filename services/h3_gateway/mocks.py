"""Offline-only adapters. No provider credentials, endpoints or network clients."""

import subprocess
from uuid import uuid4


class MockManagement:
    def __init__(self, store):
        self.store = store

    def boot(self, db, row):
        instance = db.execute("""SELECT instance_id FROM mock_instances i WHERE status='shutdown'
            AND NOT EXISTS (SELECT 1 FROM instance_leases l WHERE l.instance_id=i.instance_id
                            AND released_at IS NULL) FOR UPDATE SKIP LOCKED LIMIT 1""").fetchone()
        if not instance:
            return None
        name = instance["instance_id"]
        db.execute(
            """INSERT INTO instance_leases(task_id,instance_id,tenant_id,last_observed_status)
                      VALUES (%s,%s,%s,'running')""",
            (row["gateway_task_id"], name, row["tenant_id"]),
        )
        db.execute(
            "UPDATE mock_instances SET status='running' WHERE instance_id=%s", (name,)
        )
        return name

    def release(self, name):
        with self.store.connect() as db:
            db.execute(
                """UPDATE mock_instances SET status='shutdown', release_calls=release_calls+1
                          WHERE instance_id=%s""",
                (name,),
            )

    def status(self, db, name):
        return db.execute(
            "SELECT status FROM mock_instances WHERE instance_id=%s", (name,)
        ).fetchone()["status"]


class MockComfyUI:
    def __init__(self, store):
        self.store = store

    def submit(self, task_id):
        prompt = uuid4().hex
        with self.store.connect() as db:
            db.execute(
                "INSERT INTO mock_prompts(prompt_id,task_id) VALUES (%s,%s)",
                (prompt, task_id),
            )
        return prompt

    def history(self, prompt):
        with self.store.connect() as db:
            return bool(
                db.execute(
                    "UPDATE mock_prompts SET polls=polls+1 WHERE prompt_id=%s RETURNING polls",
                    (prompt,),
                ).fetchone()
            )

    def fetch(self, prompt, request, path):
        # The isolated fixture contains no user content. No user-supplied command arguments.
        args = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=size=1344x768:rate=2",
        ]
        if request.generate_audio:
            args += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-c:a", "aac"]
        args += ["-t", str(request.duration_sec), "-c:v", "mpeg4", str(path)]
        subprocess.run(args, check=True, timeout=45, capture_output=True)
