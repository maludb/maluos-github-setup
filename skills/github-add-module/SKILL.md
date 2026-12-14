---
name: github-add-module
description: Add a MaluOS module that was installed after the organization's repository was set up - one that was forgotten, or a new one - to the repository at /srv/apps. Use when the operator says "we added a module", "we installed doccloud, add it to our repo", "we forgot a module", or when a save or check reports a module that is installed but not in the repository.
---

# A module installed later

```bash
ROOT=/usr/local/share/maluos/claude-plugins/maluos-github-setup
$ROOT/scripts/preflight.py --human          # the modules marked NOT in the repository
$ROOT/scripts/adopt.py --plan
$ROOT/scripts/adopt.py                      # all of them; or: adopt.py KEY   (a directory without maludb-os.json: --include DIR)
$ROOT/scripts/save.py -m "Add the KEY module"
$ROOT/scripts/verify.py
```

- No confirmation is needed for modules the operator named. When `--plan` shows others they did not
  mention, say which in one line and adopt them too unless told otherwise.
- The module is imported as the upstream's files at the installed commit, then this server's changes;
  its own `.git` moves to `/srv/apps/.upstream-git/`. No file of the running application is modified.
- `no repository at /srv/apps yet`: this is a first setup; use `/github-setup`.
- The rules of `/github-setup` apply (scripts only, no secret opened, stops are stops);
  `../github-setup/references/troubleshooting.md` explains each message.
- Report: the module added, the upstream commit it came from, and the repository's URL.
