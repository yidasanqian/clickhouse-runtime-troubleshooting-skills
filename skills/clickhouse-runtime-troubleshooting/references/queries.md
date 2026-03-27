# ClickHouse Runtime Troubleshooting Queries

Use these commands as a cookbook. Prefer running the smallest query that proves the next step.
If Python is available, prefer `scripts/ch_troubleshoot.py` and use this file as the shell fallback.

## Container status

```powershell
docker ps -a --format "table {{.Names}}\t{{.Status}}\t{{.Image}}"
docker logs --tail 200 llm-api-gateway-clickhouse-1
```

## Business tables vs system tables

```sql
SELECT name, uuid, engine, total_rows, total_bytes
FROM system.tables
WHERE database = 'default'
ORDER BY total_bytes DESC
FORMAT Vertical;
```

```sql
SELECT name, uuid, engine, total_rows, total_bytes
FROM system.tables
WHERE database = 'system'
  AND name IN ('metric_log', 'text_log', 'trace_log', 'query_log', 'part_log')
ORDER BY total_bytes DESC
FORMAT Vertical;
```

```sql
SELECT table, count() AS active_parts, sum(rows) AS rows, formatReadableSize(sum(bytes_on_disk)) AS bytes
FROM system.parts
WHERE database = 'default' AND active
GROUP BY table
ORDER BY sum(bytes_on_disk) DESC
FORMAT Vertical;
```

```sql
SELECT database, table, count() AS active_parts, sum(rows) AS rows, formatReadableSize(sum(bytes_on_disk)) AS bytes
FROM system.parts
WHERE active AND database = 'system'
  AND table IN ('metric_log', 'text_log', 'trace_log', 'query_log', 'part_log')
GROUP BY database, table
ORDER BY sum(bytes_on_disk) DESC
FORMAT Vertical;
```

## Active merges and merge failures

```sql
SELECT *
FROM system.merges
FORMAT Vertical;
```

```sql
SELECT event_time, thread_name, level, logger_name, left(message, 160) AS msg
FROM system.text_log
WHERE event_time >= now() - INTERVAL 5 MINUTE
  AND logger_name = 'MergeTreeBackgroundExecutor'
ORDER BY event_time DESC
LIMIT 20
FORMAT Vertical;
```

## Trace log diagnosis

```sql
SELECT trace_type, count() AS rows
FROM system.trace_log
GROUP BY trace_type
ORDER BY rows DESC
FORMAT Vertical;
```

```sql
SELECT if(query_id = '', '<empty>', query_id) AS qid, trace_type, count() AS rows
FROM system.trace_log
GROUP BY qid, trace_type
ORDER BY rows DESC
LIMIT 20
FORMAT Vertical;
```

```sql
SELECT toStartOfHour(event_time) AS h, trace_type, count() AS rows
FROM system.trace_log
WHERE event_date >= today() - 1
GROUP BY h, trace_type
ORDER BY h DESC, trace_type
FORMAT Vertical;
```

## Profiler settings

```sql
SELECT name, value, changed
FROM system.settings
WHERE name IN (
  'query_profiler_real_time_period_ns',
  'query_profiler_cpu_time_period_ns',
  'memory_profiler_step',
  'memory_profiler_sample_probability',
  'trace_profile_events'
)
ORDER BY name
FORMAT Vertical;
```

```sql
SELECT name, value, changed
FROM system.server_settings
WHERE name IN (
  'total_memory_profiler_step',
  'total_memory_tracker_sample_probability'
)
ORDER BY name
FORMAT Vertical;
```

## Recent-row verification

```sql
SELECT count() AS rows_last_min
FROM system.metric_log
WHERE event_time >= now() - INTERVAL 1 MINUTE
FORMAT Vertical;
```

```sql
SELECT trace_type, count() AS rows_last_min
FROM system.trace_log
WHERE event_time >= now() - INTERVAL 1 MINUTE
GROUP BY trace_type
ORDER BY trace_type
FORMAT Vertical;
```

```sql
SELECT count() AS merge_errors_last_min
FROM system.text_log
WHERE event_time >= now() - INTERVAL 1 MINUTE
  AND logger_name = 'MergeTreeBackgroundExecutor'
FORMAT Vertical;
```

## Cleanup after source is stopped

```sql
TRUNCATE TABLE system.metric_log;
TRUNCATE TABLE system.text_log;
TRUNCATE TABLE system.trace_log;
```

Use only the tables required for the current cleanup.
