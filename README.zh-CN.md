# ClickHouse 运行时故障排查技能

面向 ClickHouse 运行时问题的实战排查指南：

- CPU 高占用与后台 merge 压力
- `system.metric_log` / `system.text_log` / `system.trace_log` 快速膨胀
- 后台 merge 触发内存超限
- 在清理系统日志表前进行安全校验

## 安装

```bash
npx skills add yidasanqian/clickhouse-runtime-troubleshooting-skills
```

仅安装到指定 agent：

```bash
npx skills add yidasanqian/clickhouse-runtime-troubleshooting-skills \
  --skill clickhouse-runtime-troubleshooting \
  --agent claude-code codex opencode
```

如果 Windows 下符号链接权限受限，可追加 `--copy`。

## 使用

向你的 agent 提供具体症状，例如：

- “ClickHouse CPU 到 300% 了，帮我定位原因。”
- “`system.trace_log` 一直变大，应该先查什么？”
- “MergeTree 后台 merge 报 memory limit exceeded。”

该技能会按安全流程推进：

1. 收集证据（`system.merges`、`system.parts`、各日志表体积）
2. 区分业务负载与内部 profiler/system log 噪声
3. 在任何破坏性清理前先做校验
4. 给出明确的下一步动作

## 验证安装

```bash
npx skills add yidasanqian/clickhouse-runtime-troubleshooting-skills --list
```

预期技能名：

- `clickhouse-runtime-troubleshooting`

## 仓库结构

```text
skills/
  clickhouse-runtime-troubleshooting/
    SKILL.md
    agents/openai.yaml
    references/queries.md
    scripts/ch_troubleshoot.py
```
