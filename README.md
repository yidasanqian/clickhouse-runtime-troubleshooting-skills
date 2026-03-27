# ClickHouse Runtime Troubleshooting Skills

This repository packages the `clickhouse-runtime-troubleshooting` skill in a layout that works with the `npx skills` ecosystem.

It is intended for agents that support Skills via `skills.sh`, including Claude Code, Codex, and OpenCode. The same repository can be installed into one agent, multiple agents, or all supported agents.

## Included Skill

- `clickhouse-runtime-troubleshooting`

What it does:

- Diagnoses ClickHouse CPU spikes
- Distinguishes business-table load from `system.metric_log`, `system.text_log`, and `system.trace_log`
- Checks profiler settings and active merges
- Provides safe cleanup checks before destructive truncation
- Includes an executable Python helper: `scripts/ch_troubleshoot.py`

## Repository Layout

```text
skills/
  clickhouse-runtime-troubleshooting/
    SKILL.md
    agents/openai.yaml
    references/queries.md
    scripts/ch_troubleshoot.py
```

## Install With npx skills

Replace `<owner>/<repo>` with the GitHub repository you publish this folder to.

List available skills without installing:

```bash
npx skills add <owner>/<repo> --list
```

Install only this skill into specific agents:

```bash
npx skills add <owner>/<repo> \
  --skill clickhouse-runtime-troubleshooting \
  --agent claude-code codex opencode
```

Install into all supported agents:

```bash
npx skills add <owner>/<repo> \
  --skill clickhouse-runtime-troubleshooting \
  --agent '*' \
  -y
```

Install globally instead of project-local:

```bash
npx skills add <owner>/<repo> \
  --skill clickhouse-runtime-troubleshooting \
  --agent claude-code codex opencode \
  -g
```

On Windows, if symlink behavior is restricted, add `--copy`:

```bash
npx skills add <owner>/<repo> \
  --skill clickhouse-runtime-troubleshooting \
  --agent claude-code codex opencode \
  --copy
```

## OpenClaw Note

This repo is structured for the `npx skills` ecosystem.

I verified that `skills.sh` explicitly lists support for Claude Code, Codex, and OpenCode. I did not find an official `openclaw` agent identifier in the published agent list. If you mean another agent in the same ecosystem, publish this repo first, then replace the `--agent` value with that platform's exact supported id, or use `--agent '*'` to target all supported agents.

## Publishing Workflow

1. Create a new GitHub repository for this folder.
2. Push this folder as the repository root.
3. Verify the remote repo layout still contains `skills/clickhouse-runtime-troubleshooting/SKILL.md`.
4. Test discovery with:

```bash
npx skills add <owner>/<repo> --list
```

5. Test installation into one agent first:

```bash
npx skills add <owner>/<repo> --skill clickhouse-runtime-troubleshooting --agent codex
```

6. Then install into the rest of the target agents.

## Repository Bootstrap

If you want this folder to become its own standalone Git repository, run from this directory:

```bash
git init -b main
git add .
git status
```

Then connect a remote and push:

```bash
git remote add origin <your-github-repo-url>
git push -u origin main
```

I intentionally did not add a license file automatically. Choose and add one before publishing publicly if you want others to reuse the repository without ambiguity.

## Local Development

If npm cache permissions are constrained on Windows, set a writable cache directory before invoking `npx skills`:

```powershell
$env:NPM_CONFIG_CACHE = "$PWD\\.npm-cache"
npx skills --help
```

## Skill Source

The packaged skill source lives under:

- `skills/clickhouse-runtime-troubleshooting/SKILL.md`

The executable helper lives under:

- `skills/clickhouse-runtime-troubleshooting/scripts/ch_troubleshoot.py`
