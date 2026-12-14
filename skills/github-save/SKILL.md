---
name: github-save
description: Commit and push what changed in the organization's MaluOS system - the modules under /srv/apps and the kernel in /var/www - to its GitHub repository. Use after finishing a customization or integration change, or when the operator says "save this", "commit our changes", "push to our repo".
---

# Save the work

```bash
/usr/local/share/maluos/claude-plugins/maluos-github-setup/scripts/save.py -m "What changed, in one line"
```

- Write the message from what was actually changed and why ("Help Desk tickets open an HR case for
  payroll questions"), not a file list.
- It refreshes `kernel/` from `/var/www`, checks for secrets, commits and pushes. Do not `git add` or
  `git commit` yourself, and never `git add -f`.
- `STOP … must not go into the repository`: nothing was committed. Report the file names; do not open
  them. A secret goes in the module's `.gitignore` and its value in `config/.env`; then save again.
- `KEY is installed but not in the repository`: say so and offer `/github-add-module`.
- `committed, but NOT pushed`: the work is safe on the server; say why GitHub refused.
