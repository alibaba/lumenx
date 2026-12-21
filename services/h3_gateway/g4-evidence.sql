-- Operator only. Bind tenant and task as SQL literals via psql -v.
BEGIN READ ONLY;
SET LOCAL statement_timeout = '15s';
SELECT t.normalized_request_json->>'lumenx_request_id' AS request_id,
       t.normalized_request_json->>'lumenx_attempt_id' AS attempt_id,
       t.gateway_task_id, t.prompt_id, t.instance_id, t.runtime_binding,
       t.generation_status, t.release_status, t.error_code,
       (t.prompt_id IS NOT NULL) AS prompt_receipt_saved,
       o.metadata->>'sha256' AS sha256, o.metadata->>'width' AS width,
       o.metadata->>'height' AS height, o.metadata->>'duration_sec' AS duration_sec,
       o.metadata->>'has_audio' AS has_audio, o.metadata->>'size_bytes' AS size_bytes,
       encode(sha256(b.content),'hex') = o.metadata->>'sha256' AS stored_hash_matches,
       o.expires_at > now() AS download_window_open,
       t.output_persisted_at <= t.release_started_at AS persisted_before_release,
       l.last_observed_status = 'shutdown' AND l.released_at IS NOT NULL AS shutdown_confirmed,
       extract(epoch FROM (e.fetch_at - t.inference_started_at)) AS inference_seconds,
       extract(epoch FROM (t.output_persisted_at - e.fetch_at)) AS fetch_and_store_seconds,
       extract(epoch FROM (t.released_at - t.release_started_at)) AS release_seconds,
       'unknown' AS cost_status, NULL::numeric AS cost_amount,
       NULL::integer AS actual_prompt_posts, NULL::boolean AS manual_intervention
FROM generation_tasks t
LEFT JOIN task_outputs o ON o.task_id = t.gateway_task_id
LEFT JOIN gateway_objects b ON b.task_id = t.gateway_task_id AND b.kind = 'output'
LEFT JOIN instance_leases l ON l.task_id = t.gateway_task_id
LEFT JOIN LATERAL (
    SELECT min(created_at) AS fetch_at FROM task_events
    WHERE task_id = t.gateway_task_id AND phase = 'output_fetch'
) e ON true
WHERE t.tenant_id = :'tenant' AND t.gateway_task_id = :'task' AND t.runtime_binding <> '{}';
COMMIT;
