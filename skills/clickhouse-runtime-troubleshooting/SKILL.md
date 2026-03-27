---
name: clickhouse-runtime-troubleshooting
description: Use when diagnosing ClickHouse containers with high CPU, memory limit exceeded during MergeTree background merges, rapidly growing system.trace_log/system.metric_log/system.text_log, or when you need to distinguish business-table load from ClickHouse internal profiler and system-log noise before changing config or truncating system tables.
---

# ClickHouse Runtime Troubleshooting

## Overview

Use this skill to debug ClickHouse runtime pressure with evidence first.
Focus on proving whether the load comes from business tables, system log tables, profiler settings, or background merges before changing config or truncating data.

If Python is available, prefer `scripts/ch_troubleshoot.py`.
If Python is not available, fall back to the current shell and use `references/queries.md`.

## Workflow

```dot
digraph flow {
  rankdir=LR;
  symptom [label="Observe symptom", shape=box];
  source [label="Business tables or system tables?", shape=diamond];
  merges [label="Inspect merges, system tables,\ntext_log, trace_log", shape=box];
  config [label="Inspect profiler and\nsystem log config", shape=box];
  stop [label="Stop new growth\nfirst", shape=box];
  cleanup [label="Then truncate history\nand verify", shape=box];

  symptom -> source;
  source -> merges;
  merges -> config;
  config -> stop;
  stop -> cleanup;
}
```

## Script-first workflow

Preferred entrypoints:

- `python scripts/ch_troubleshoot.py summary`
- `python scripts/ch_troubleshoot.py merges`
- `python scripts/ch_troubleshoot.py profiles`
- `python scripts/ch_troubleshoot.py trace-log`
- `python scripts/ch_troubleshoot.py recent-errors`
- `python scripts/ch_troubleshoot.py cleanup-check --table metric_log`
- `python scripts/ch_troubleshoot.py cleanup --table metric_log --confirm "TRUNCATE system.metric_log"`

Use `--json` when another agent or script should consume the output.

Fallback rule:

- If Python is available, use the script.
- If Python is unavailable, read `references/queries.md` and run the equivalent commands in the current shell.
- Do not block on the script when shell execution can prove the same point faster.

## Step 1: Confirm the symptom source

Start with runtime evidence, not configuration guesses.

- Check container state, recent logs, and active merges.
- Compare `default` business tables against `system` tables.
- Treat `system.metric_log`, `system.trace_log`, and `system.text_log` as first-class suspects when CPU spikes are intermittent.

In this repo, the typical pattern is:

- Langfuse writes to ClickHouse.
- ClickHouse background merges retry under memory pressure.
- `system.text_log` grows from repeated merge errors.
- `system.trace_log` can explode if memory profiling is on.
- `system.metric_log` can become both the signal source and the thing being merged.

Read `references/queries.md` for the exact SQL and Docker commands behind the script.

## Step 2: Distinguish business load from internal log noise

Run these checks in order:

1. Inspect `system.tables` and `system.parts` for both `default` and `system`.
2. Inspect `system.merges` to see which table is actively merging.
3. Inspect `system.text_log` for repeated `MergeTreeBackgroundExecutor` errors.
4. Inspect `system.trace_log` by `trace_type` and `query_id`.

Interpretation rules:

- If `default` tables are small but `system.metric_log` or `system.trace_log` are large, the pressure is internal, not user data.
- If `system.merges` points to `system.metric_log`, do not blame Langfuse business tables first.
- If `trace_log` is dominated by `Memory` and `MemoryPeak`, memory profiling is still active somewhere.
- If repeated merge errors reference the same UUID-like prefix, map that back to the table before changing anything.

## Step 3: Check profiler and system-log settings

Inspect both user-level and server-level settings.

User-level:

- `query_profiler_real_time_period_ns`
- `query_profiler_cpu_time_period_ns`
- `memory_profiler_step`
- `memory_profiler_sample_probability`
- `trace_profile_events`

Server-level:

- `total_memory_profiler_step`
- `total_memory_tracker_sample_probability`
- `metric_log` collection settings

Important distinction:

- Turning off `query_profiler_*` is not enough.
- `trace_log` growth can continue if `memory_profiler_step` or `total_memory_profiler_step` stay non-zero.

## Step 4: Stop new growth before cleanup

Always stop the source before truncating history.

Preferred order:

1. Disable memory profiling.
2. Disable or slow `metric_log` if it is the pressure source.
3. Restart ClickHouse.
4. Verify that new rows stop appearing in the affected system tables.
5. Only then truncate historical tables.

Do not truncate first unless you are explicitly accepting that the table may immediately regrow and resume merges.

Use `cleanup-check` before `cleanup`.

## Step 5: Clean up safely

Once new growth has stopped:

- Truncate `system.metric_log` if old metric parts are still retrying merges.
- Truncate `system.text_log` if repeated historical errors make verification noisy.
- Truncate `system.trace_log` if profiler history is large and no longer useful.

Common cleanup sequence:

```sql
TRUNCATE TABLE system.metric_log;
TRUNCATE TABLE system.text_log;
TRUNCATE TABLE system.trace_log;
```

Only run the tables you actually need.

The script safety model is:

- `cleanup-check` is read-only.
- `cleanup` requires `--confirm` or `--yes`.
- `cleanup` defaults to refusing execution if the pre-check still shows new writes or active merges.
- Use `--force` only when you intentionally want to override that refusal.

## Verification

After every config or cleanup action, verify all of the following:

- `system.merges` is empty or no longer points at the problematic table.
- Recent `system.text_log` no longer shows fresh `MergeTreeBackgroundExecutor` errors.
- Recent `system.metric_log` has no new rows if you disabled it.
- Recent `system.trace_log` has no new `Memory` or `MemoryPeak` rows if profiling was disabled.

Use a short waiting window and re-check. A single immediate query is not enough.

## Repo-specific locations

In this repo, inspect these files first when the issue is config-related:

- `docker-compose.local.yml`
- `docker-compose.prd.yml`
- `clickhouse/config.d/logging.xml`
- `clickhouse/config.d/system-logs.xml`
- `clickhouse/users.d/profiler.xml`

Use the runtime evidence to justify every config change.

## Common Mistakes

- Blaming business tables without checking `system.merges`.
- Turning off only `query_profiler_*` and missing memory profiler settings.
- Truncating `trace_log` or `metric_log` before stopping new writes.
- Treating `system.trace_log` row count alone as proof of current activity. Check recent rows, not just totals.
- Assuming a container restart reloaded config when the container was only left running. Re-check effective settings after restart.

## Quick Reference

- Need to know what is merging now: query `system.merges`.
- Need to know whether growth is internal: compare `default` and `system` table sizes.
- Need to know whether memory profiling is active: query `system.settings` and `system.server_settings`.
- Need to stop historical retry pressure: disable the source, restart, verify no new rows, then truncate.
- Need a fast starting point: run `python scripts/ch_troubleshoot.py summary`.
