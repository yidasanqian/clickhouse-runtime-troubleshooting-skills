# ClickHouse Runtime Troubleshooting Skill

Practical troubleshooting guidance for ClickHouse runtime incidents:

- high CPU and background merge pressure
- fast-growing `system.metric_log` / `system.text_log` / `system.trace_log`
- memory-limit exceptions during merges
- safe verification before truncating system log tables

## Install

```bash
npx skills add yidasanqian/clickhouse-runtime-troubleshooting-skills
```

Install only this skill to specific agents:

```bash
npx skills add yidasanqian/clickhouse-runtime-troubleshooting-skills \
  --skill clickhouse-runtime-troubleshooting \
  --agent claude-code codex opencode
```

If Windows symlink permissions are limited, add `--copy`.

## Use

Ask your agent with concrete symptoms, for example:

- "ClickHouse CPU is 300%, help me diagnose."
- "My `system.trace_log` keeps growing, what should I check first?"
- "MergeTree reports memory limit exceeded during background merges."

The skill will drive a safe flow:

1. collect evidence (`system.merges`, `system.parts`, log table sizes)
2. separate business workload from internal profiler/system log noise
3. validate before any destructive cleanup
4. provide clear next actions

## Verify Installation

```bash
npx skills add yidasanqian/clickhouse-runtime-troubleshooting-skills --list
```

Expected skill name:

- `clickhouse-runtime-troubleshooting`

## Repository Layout

```text
skills/
  clickhouse-runtime-troubleshooting/
    SKILL.md
    agents/openai.yaml
    references/queries.md
    scripts/ch_troubleshoot.py
```
