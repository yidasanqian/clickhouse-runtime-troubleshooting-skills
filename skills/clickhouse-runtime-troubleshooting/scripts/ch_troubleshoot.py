#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from typing import Any


DEFAULT_CONTAINER = "llm-api-gateway-clickhouse-1"
DEFAULT_DATABASE = "default"
ALLOWED_CLEANUP_TABLES = {"metric_log", "text_log", "trace_log"}


class ToolError(RuntimeError):
    pass


@dataclass
class CommandResult:
    stdout: str
    stderr: str
    returncode: int


def run_command(args: list[str], check: bool = True) -> CommandResult:
    proc = subprocess.run(args, capture_output=True, text=True)
    result = CommandResult(proc.stdout.strip(), proc.stderr.strip(), proc.returncode)
    if check and proc.returncode != 0:
        detail = result.stderr or result.stdout or f"command failed: {' '.join(args)}"
        raise ToolError(detail)
    return result


def docker_command(*args: str, check: bool = True) -> CommandResult:
    return run_command(["docker", *args], check=check)


def clickhouse_query(container: str, sql: str) -> dict[str, Any]:
    result = docker_command(
        "exec",
        container,
        "clickhouse-client",
        "--query",
        f"{sql.rstrip().rstrip(';')} FORMAT JSON",
    )
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ToolError(f"failed to parse ClickHouse JSON output: {exc}\n{result.stdout}") from exc


def query_rows(container: str, sql: str) -> list[dict[str, Any]]:
    return clickhouse_query(container, sql).get("data", [])


def query_scalar(container: str, sql: str, key: str) -> Any:
    rows = query_rows(container, sql)
    if not rows:
        return None
    return rows[0].get(key)


def container_state(container: str) -> dict[str, Any]:
    result = docker_command("inspect", container, "--format", "{{json .State}}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ToolError(f"failed to parse docker inspect output: {exc}\n{result.stdout}") from exc


def profiler_settings(container: str) -> dict[str, list[dict[str, Any]]]:
    user_rows = query_rows(
        container,
        """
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
        """,
    )
    server_rows = query_rows(
        container,
        """
        SELECT name, value, changed
        FROM system.server_settings
        WHERE name IN (
          'total_memory_profiler_step',
          'total_memory_tracker_sample_probability'
        )
        ORDER BY name
        """,
    )
    return {"user": user_rows, "server": server_rows}


def active_merges(container: str) -> list[dict[str, Any]]:
    return query_rows(
        container,
        """
        SELECT database, table, elapsed, progress, num_parts, memory_usage, result_part_name
        FROM system.merges
        ORDER BY elapsed DESC
        """,
    )


def business_tables(container: str, database: str) -> list[dict[str, Any]]:
    return query_rows(
        container,
        f"""
        SELECT name, uuid, engine, total_rows, total_bytes
        FROM system.tables
        WHERE database = '{database}'
        ORDER BY total_bytes DESC
        LIMIT 10
        """,
    )


def system_log_tables(container: str) -> list[dict[str, Any]]:
    return query_rows(
        container,
        """
        SELECT name, uuid, engine, total_rows, total_bytes
        FROM system.tables
        WHERE database = 'system'
          AND name IN ('metric_log', 'text_log', 'trace_log', 'query_log', 'part_log')
        ORDER BY total_bytes DESC
        """,
    )


def recent_merge_errors(container: str, minutes: int) -> list[dict[str, Any]]:
    return query_rows(
        container,
        f"""
        SELECT event_time, thread_name, level, logger_name, left(message, 200) AS msg
        FROM system.text_log
        WHERE event_time >= now() - INTERVAL {minutes} MINUTE
          AND logger_name = 'MergeTreeBackgroundExecutor'
        ORDER BY event_time DESC
        LIMIT 20
        """,
    )


def merge_error_count(container: str, minutes: int) -> int:
    value = query_scalar(
        container,
        f"""
        SELECT count() AS merge_errors_last_window
        FROM system.text_log
        WHERE event_time >= now() - INTERVAL {minutes} MINUTE
          AND logger_name = 'MergeTreeBackgroundExecutor'
        """,
        "merge_errors_last_window",
    )
    return int(value or 0)


def trace_type_distribution(container: str) -> list[dict[str, Any]]:
    return query_rows(
        container,
        """
        SELECT trace_type, count() AS rows
        FROM system.trace_log
        GROUP BY trace_type
        ORDER BY rows DESC
        """,
    )


def trace_hot_queries(container: str) -> list[dict[str, Any]]:
    return query_rows(
        container,
        """
        SELECT if(query_id = '', '<empty>', query_id) AS qid, trace_type, count() AS rows
        FROM system.trace_log
        GROUP BY qid, trace_type
        ORDER BY rows DESC
        LIMIT 20
        """,
    )


def trace_recent_growth(container: str, minutes: int) -> list[dict[str, Any]]:
    return query_rows(
        container,
        f"""
        SELECT trace_type, count() AS rows_last_window
        FROM system.trace_log
        WHERE event_time >= now() - INTERVAL {minutes} MINUTE
        GROUP BY trace_type
        ORDER BY trace_type
        """,
    )


def default_parts(container: str, database: str) -> list[dict[str, Any]]:
    return query_rows(
        container,
        f"""
        SELECT table, count() AS active_parts, sum(rows) AS rows, formatReadableSize(sum(bytes_on_disk)) AS bytes
        FROM system.parts
        WHERE database = '{database}' AND active
        GROUP BY table
        ORDER BY sum(bytes_on_disk) DESC
        LIMIT 10
        """,
    )


def system_parts(container: str) -> list[dict[str, Any]]:
    return query_rows(
        container,
        """
        SELECT table, count() AS active_parts, sum(rows) AS rows, formatReadableSize(sum(bytes_on_disk)) AS bytes
        FROM system.parts
        WHERE active AND database = 'system'
          AND table IN ('metric_log', 'text_log', 'trace_log', 'query_log', 'part_log')
        GROUP BY table
        ORDER BY sum(bytes_on_disk) DESC
        """,
    )


def metric_rows_last_window(container: str, minutes: int) -> int:
    value = query_scalar(
        container,
        f"""
        SELECT count() AS rows_last_window
        FROM system.metric_log
        WHERE event_time >= now() - INTERVAL {minutes} MINUTE
        """,
        "rows_last_window",
    )
    return int(value or 0)


def trace_rows_last_window(container: str, minutes: int) -> int:
    value = query_scalar(
        container,
        f"""
        SELECT count() AS rows_last_window
        FROM system.trace_log
        WHERE event_time >= now() - INTERVAL {minutes} MINUTE
        """,
        "rows_last_window",
    )
    return int(value or 0)


def table_total(container: str, table: str) -> dict[str, Any]:
    rows = query_rows(
        container,
        f"""
        SELECT name, total_rows, total_bytes
        FROM system.tables
        WHERE database = 'system' AND name = '{table}'
        """,
    )
    return rows[0] if rows else {"name": table, "total_rows": None, "total_bytes": None}


def cleanup_check(container: str, table: str, minutes: int) -> dict[str, Any]:
    if table not in ALLOWED_CLEANUP_TABLES:
        raise ToolError(f"cleanup only supports: {', '.join(sorted(ALLOWED_CLEANUP_TABLES))}")

    reasons: list[str] = []
    merge_rows = [row for row in active_merges(container) if row.get("database") == "system" and row.get("table") == table]

    recent_rows = None
    if table == "metric_log":
        recent_rows = metric_rows_last_window(container, minutes)
        if recent_rows > 0:
            reasons.append(f"system.metric_log still has {recent_rows} new rows in the last {minutes} minute(s)")
    elif table == "trace_log":
        recent_rows = trace_rows_last_window(container, minutes)
        if recent_rows > 0:
            reasons.append(f"system.trace_log still has {recent_rows} new rows in the last {minutes} minute(s)")
    elif table == "text_log":
        recent_rows = merge_error_count(container, minutes)
        if recent_rows > 0:
            reasons.append(f"system.text_log still records {recent_rows} MergeTreeBackgroundExecutor errors in the last {minutes} minute(s)")

    if merge_rows:
        reasons.append(f"system.{table} still has {len(merge_rows)} active merge task(s)")

    return {
        "table": table,
        "allowed": not reasons,
        "reasons": reasons,
        "recent_rows_or_errors": recent_rows,
        "active_merges": merge_rows,
        "totals": table_total(container, table),
    }


def run_cleanup(container: str, table: str, minutes: int, confirm: str | None, yes: bool, force: bool) -> dict[str, Any]:
    check = cleanup_check(container, table, minutes)
    expected = f"TRUNCATE system.{table}"
    if not yes and confirm != expected:
        raise ToolError(
            "destructive cleanup requires explicit confirmation: "
            f'pass --confirm "{expected}" or --yes with --table {table}'
        )
    if not check["allowed"] and not force:
        raise ToolError(
            "cleanup pre-check failed. Re-run with --force only if you intentionally want to truncate anyway.\n"
            + "\n".join(f"- {reason}" for reason in check["reasons"])
        )

    docker_command(
        "exec",
        container,
        "clickhouse-client",
        "--query",
        f"TRUNCATE TABLE system.{table}",
    )
    result = table_total(container, table)
    return {"table": table, "cleanup_check": check, "after": result}


def to_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def print_section(title: str, rows: list[dict[str, Any]]) -> None:
    print(f"[{title}]")
    if not rows:
        print("  (empty)")
        return
    for row in rows:
        print(f"  - {json.dumps(row, ensure_ascii=False)}")


def print_summary(data: dict[str, Any]) -> None:
    state = data["container_state"]
    health = state.get("Health", {})
    print(f"container: {data['container']}")
    print(f"status: {state.get('Status')}")
    if health:
        print(f"health: {health.get('Status')} (failing_streak={health.get('FailingStreak')})")
    print(f"recent_merge_errors: {data['recent_merge_error_count']}")
    print(f"active_merges: {len(data['active_merges'])}")
    print_section("default_tables", data["default_tables"])
    print_section("system_log_tables", data["system_log_tables"])
    print_section("active_merges_detail", data["active_merges"])
    print_section("profiler_user", data["profiler"]["user"])
    print_section("profiler_server", data["profiler"]["server"])


def command_summary(args: argparse.Namespace) -> dict[str, Any]:
    state = container_state(args.container)
    data = {
        "container": args.container,
        "container_state": state,
        "default_tables": business_tables(args.container, args.database),
        "system_log_tables": system_log_tables(args.container),
        "default_parts": default_parts(args.container, args.database),
        "system_parts": system_parts(args.container),
        "active_merges": active_merges(args.container),
        "recent_merge_error_count": merge_error_count(args.container, args.minutes),
        "profiler": profiler_settings(args.container),
    }
    if args.json:
        to_json(data)
    else:
        print_summary(data)
    return data


def command_merges(args: argparse.Namespace) -> dict[str, Any]:
    data = {
        "container": args.container,
        "active_merges": active_merges(args.container),
        "default_parts": default_parts(args.container, args.database),
        "system_parts": system_parts(args.container),
    }
    if args.json:
        to_json(data)
    else:
        print_section("active_merges", data["active_merges"])
        print_section("default_parts", data["default_parts"])
        print_section("system_parts", data["system_parts"])
    return data


def command_profiles(args: argparse.Namespace) -> dict[str, Any]:
    data = {"container": args.container, "profiler": profiler_settings(args.container)}
    if args.json:
        to_json(data)
    else:
        print_section("profiler_user", data["profiler"]["user"])
        print_section("profiler_server", data["profiler"]["server"])
    return data


def command_trace_log(args: argparse.Namespace) -> dict[str, Any]:
    data = {
        "container": args.container,
        "distribution": trace_type_distribution(args.container),
        "hot_queries": trace_hot_queries(args.container),
        "recent_growth": trace_recent_growth(args.container, args.minutes),
    }
    if args.json:
        to_json(data)
    else:
        print_section("trace_distribution", data["distribution"])
        print_section("trace_recent_growth", data["recent_growth"])
        print_section("trace_hot_queries", data["hot_queries"])
    return data


def command_recent_errors(args: argparse.Namespace) -> dict[str, Any]:
    rows = recent_merge_errors(args.container, args.minutes)
    data = {"container": args.container, "rows": rows, "count": len(rows)}
    if args.json:
        to_json(data)
    else:
        print(f"recent_merge_error_rows: {len(rows)}")
        print_section("recent_errors", rows)
    return data


def command_cleanup_check(args: argparse.Namespace) -> dict[str, Any]:
    data = cleanup_check(args.container, args.table, args.minutes)
    if args.json:
        to_json(data)
    else:
        print(f"table: system.{data['table']}")
        print(f"allowed: {data['allowed']}")
        print(f"recent_rows_or_errors: {data['recent_rows_or_errors']}")
        print_section("active_merges", data["active_merges"])
        if data["reasons"]:
            print("[reasons]")
            for reason in data["reasons"]:
                print(f"  - {reason}")
    return data


def command_cleanup(args: argparse.Namespace) -> dict[str, Any]:
    data = run_cleanup(args.container, args.table, args.minutes, args.confirm, args.yes, args.force)
    if args.json:
        to_json(data)
    else:
        print(f"truncated: system.{args.table}")
        print_section("post_cleanup_totals", [data["after"]])
    return data


def add_common_flags(parser: argparse.ArgumentParser, include_database: bool = False) -> None:
    parser.add_argument("--container", default=DEFAULT_CONTAINER, help=f"ClickHouse container name (default: {DEFAULT_CONTAINER})")
    parser.add_argument("--minutes", type=int, default=5, help="Lookback window in minutes for recent checks")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    if include_database:
        parser.add_argument("--database", default=DEFAULT_DATABASE, help=f"Business database to inspect (default: {DEFAULT_DATABASE})")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Diagnose ClickHouse runtime issues from the Docker host.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    summary = subparsers.add_parser("summary", help="Run a high-level summary across tables, merges, errors, and profiler settings")
    add_common_flags(summary, include_database=True)
    summary.set_defaults(func=command_summary)

    merges = subparsers.add_parser("merges", help="Inspect active merges and part distribution")
    add_common_flags(merges, include_database=True)
    merges.set_defaults(func=command_merges)

    profiles = subparsers.add_parser("profiles", help="Inspect user-level and server-level profiler settings")
    add_common_flags(profiles)
    profiles.set_defaults(func=command_profiles)

    trace_log = subparsers.add_parser("trace-log", help="Inspect trace_log distribution, hot query ids, and recent growth")
    add_common_flags(trace_log)
    trace_log.set_defaults(func=command_trace_log)

    recent_errors = subparsers.add_parser("recent-errors", help="Inspect recent MergeTree background errors from text_log")
    add_common_flags(recent_errors)
    recent_errors.set_defaults(func=command_recent_errors)

    cleanup_check_parser = subparsers.add_parser("cleanup-check", help="Check whether a system table is safe to truncate")
    add_common_flags(cleanup_check_parser)
    cleanup_check_parser.add_argument("--table", required=True, choices=sorted(ALLOWED_CLEANUP_TABLES))
    cleanup_check_parser.set_defaults(func=command_cleanup_check)

    cleanup = subparsers.add_parser("cleanup", help="Truncate a system table after explicit confirmation")
    add_common_flags(cleanup)
    cleanup.add_argument("--table", required=True, choices=sorted(ALLOWED_CLEANUP_TABLES))
    cleanup.add_argument("--confirm", help='Explicit confirmation string, e.g. --confirm "TRUNCATE system.metric_log"')
    cleanup.add_argument("--yes", action="store_true", help="Confirm cleanup for the explicitly selected single table")
    cleanup.add_argument("--force", action="store_true", help="Override failed cleanup pre-checks")
    cleanup.set_defaults(func=command_cleanup)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
        return 0
    except ToolError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
