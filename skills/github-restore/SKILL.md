---
name: github-restore
description: Rebuild a MaluOS server from the organization's own repository (one made by maluos-github-setup) - put the organization's modules and kernel code on a newly installed server and run the kernel's installer for each module. Use when the operator says "reinstall from our repo", "set up the new server from our repository", "restore our system on this machine".
---

# A new server from the organization's repository

Follow `${CLAUDE_PLUGIN_ROOT}/RESTORE.md` exactly.

- Always `restore.py --plan` first, then one confirmation.
- A kernel package version that differs from the repository's is the operator's decision; explain the
  three choices `RESTORE.md` gives and ask.
- No data is restored: databases, `storage/` and secrets come from backups. Say so in the report.
- This path is tested on scratch directories only; if a step behaves differently on the real server,
  stop and report what it said.
