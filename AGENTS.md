# Project rules

- The repo is a Claude Code plugin (`.claude-plugin/`); the skill ships as `skills/terraform-import/`, linked into `.claude/skills/` for use in this repo. Helpers there must stay **stdlib-only** Python (>= 3.11) so the skill runs with plain `python3`. Dev-only dependencies go in `pyproject.toml`'s dev group.
- Helpers must only issue read-only cloud CLI commands. Add a test asserting the command shape for any new discovery source.
- New mapping entries need the import ID format from the provider's docs and a test in `tests/test_mapping.py`.
- Test fixtures use synthetic IDs only (account `123456789012`, zero GUID subscriptions, `demo-proj`). Never commit real inventory output.
- `tests/fixtures/` is excluded from `terraform fmt` on purpose: the cleanup golden files are compared byte for byte.
- CI equivalent: `task test:ci`.
- Eval cases (`evals/`) stay offline: no `Bash` in `allowed_tools`, fixtures staged by `scaffold.sh` from `evals/fixtures/`. `task eval` costs API credits; ask before running it.
- Bump `version` in `.claude-plugin/plugin.json` when the skill's behaviour changes.
