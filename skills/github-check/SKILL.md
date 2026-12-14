---
name: github-check
description: Report the state of the organization's MaluOS repository without changing anything - which modules are in it, which installed modules are not, whether the kernel is tracked, uncommitted and unpushed changes, whether the GitHub repository is private. Use when the operator asks "is everything in our repo", "what is not committed", "check our GitHub setup".
---

# Repository check

Read-only. Run both and report what they say; change nothing.

```bash
ROOT=/usr/local/share/maluos/claude-plugins/maluos-github-setup
$ROOT/scripts/preflight.py --report
$ROOT/scripts/verify.py
```

- Give the module list as it is, then every `FAIL` and `WARN` line with what
  `../github-setup/references/troubleshooting.md` says about it.
- A module `NOT in the repository`: point at `/github-add-module`. Uncommitted changes: `/github-save`.
- `is PUBLIC`: say it first, plainly.
- Never print the contents of a `config/.env` or any file the check names.
