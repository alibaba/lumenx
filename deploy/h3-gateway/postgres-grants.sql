-- Run as the database owner inside the dedicated Gateway database after applying
-- services/h3_gateway/schema.sql:
--   psql -X -v ON_ERROR_STOP=1 \
--        -v api_role=h3_gateway_api -v worker_role=h3_gateway_worker \
--        -f deploy/h3-gateway/postgres-grants.sql
--
-- Runtime roles receive only the DML needed by their service; no DDL, DELETE on
-- tasks/outputs, TRUNCATE, or mock-table access is granted.
\set ON_ERROR_STOP on

SELECT format(
    'GRANT CONNECT ON DATABASE %I TO %I, %I',
    current_database(), :'api_role', :'worker_role'
) \gexec

GRANT USAGE ON SCHEMA public TO :"api_role", :"worker_role";

REVOKE ALL ON generation_tasks, task_events, instance_leases, gateway_objects, task_outputs
    FROM :"api_role", :"worker_role";

-- API: admit/read/cancel tasks, store input reference image, read output proof/bytes.
GRANT SELECT, INSERT, UPDATE ON generation_tasks TO :"api_role";
GRANT SELECT, INSERT ON task_events TO :"api_role";
GRANT SELECT, INSERT ON gateway_objects TO :"api_role";
GRANT SELECT ON task_outputs TO :"api_role";
GRANT USAGE, SELECT ON SEQUENCE task_events_id_seq TO :"api_role";

-- Worker: claim/advance tasks and leases, persist output, record events.
GRANT SELECT, UPDATE ON generation_tasks TO :"worker_role";
GRANT SELECT, INSERT ON task_events TO :"worker_role";
GRANT SELECT, INSERT ON gateway_objects TO :"worker_role";
GRANT INSERT ON task_outputs TO :"worker_role";
GRANT SELECT, INSERT, UPDATE, DELETE ON instance_leases TO :"worker_role";
GRANT USAGE, SELECT ON SEQUENCE task_events_id_seq TO :"worker_role";
