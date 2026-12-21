-- Stop old workers before upgrading a G2 database.
CREATE TABLE IF NOT EXISTS generation_tasks (
    gateway_task_id text PRIMARY KEY,
    tenant_id text NOT NULL,
    idempotency_key text NOT NULL,
    request_fingerprint text NOT NULL,
    normalized_request_json jsonb NOT NULL,
    generation_status text NOT NULL DEFAULT 'queued' CHECK (generation_status IN
        ('queued','preparing','running','succeeded','failed','cancelled','uncertain')),
    phase text NOT NULL DEFAULT 'admission' CHECK (phase IN
        ('admission','instance_boot','instance_ready','input_upload','comfyui_submit','inference',
         'output_fetch','output_persisted','release_requested','release_confirming')),
    release_status text NOT NULL DEFAULT 'pending' CHECK (release_status IN
        ('pending','allocating','active','releasing','released','unconfirmed','failed')),
    instance_id text,
    prompt_id text UNIQUE,
    cancel_requested boolean NOT NULL DEFAULT false,
    error_code text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    inference_started_at timestamptz,
    output_persisted_at timestamptz,
    release_started_at timestamptz,
    released_at timestamptz,
    UNIQUE (tenant_id, idempotency_key),
    CHECK (phase NOT IN ('inference','output_fetch','output_persisted') OR prompt_id IS NOT NULL),
    CHECK (generation_status <> 'succeeded' OR output_persisted_at IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS gateway_ready ON generation_tasks(updated_at)
    WHERE release_status NOT IN ('released','unconfirmed','failed');
CREATE TABLE IF NOT EXISTS instance_leases (
    task_id text PRIMARY KEY REFERENCES generation_tasks,
    instance_id text NOT NULL,
    tenant_id text NOT NULL,
    acquired_at timestamptz NOT NULL DEFAULT now(),
    released_at timestamptz,
    last_observed_status text NOT NULL,
    last_observed_at timestamptz NOT NULL DEFAULT now(),
    CHECK (released_at IS NULL OR last_observed_status = 'shutdown')
);
CREATE UNIQUE INDEX IF NOT EXISTS exclusive_instance ON instance_leases(instance_id) WHERE released_at IS NULL;
CREATE TABLE IF NOT EXISTS task_events (
    id bigserial PRIMARY KEY,
    task_id text NOT NULL REFERENCES generation_tasks,
    phase text NOT NULL,
    generation_status text NOT NULL,
    release_status text NOT NULL,
    error_code text,
    created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE generation_tasks ADD COLUMN IF NOT EXISTS runtime_binding jsonb NOT NULL DEFAULT '{}';
-- G4 has one dedicated database. An uncertain release also occupies the slot.
CREATE UNIQUE INDEX IF NOT EXISTS g4_one_live_task ON generation_tasks ((1))
    WHERE runtime_binding <> '{}' AND release_status <> 'released';
ALTER TABLE IF EXISTS mock_objects RENAME TO gateway_objects;
CREATE TABLE IF NOT EXISTS gateway_objects (
    task_id text NOT NULL REFERENCES generation_tasks,
    kind text NOT NULL CHECK (kind IN ('input','output')),
    content bytea NOT NULL,
    PRIMARY KEY (task_id, kind)
);
CREATE TABLE IF NOT EXISTS task_outputs (
    task_id text PRIMARY KEY REFERENCES generation_tasks,
    metadata jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '24 hours'
);
-- Simulated external state commits independently from worker receipts.
CREATE TABLE IF NOT EXISTS mock_instances (
    instance_id text PRIMARY KEY,
    status text NOT NULL CHECK (status IN ('shutdown','running')),
    release_calls integer NOT NULL DEFAULT 0
);
INSERT INTO mock_instances VALUES ('offline-1','shutdown',0) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS mock_prompts (
    prompt_id text PRIMARY KEY,
    task_id text NOT NULL,
    polls integer NOT NULL DEFAULT 0
);
