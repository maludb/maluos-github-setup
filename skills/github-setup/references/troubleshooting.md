# What the scripts say, and what to do

| Message | Meaning | Do |
|---|---|---|
| `sudo asks for a password for …` | the sudoers rule is not installed | the operator runs `~/maluos-github-setup/bootstrap.sh` in their own terminal |
| `STOP … N file(s) must not go into the repository` (exit 3) | a staged file has a secret's name, holds a key or token, or is over 95 MB | nothing was committed. A secret: add its path to that module's `.gitignore`, run the command again. Not a secret: only on the operator's word, add the path to `/srv/apps/.maluos-secrets-allow`. Too big: `.gitignore`; it belongs in `storage/` or a backup |
| `/srv/apps/.gitignore exists and is not this tool's` | someone made one by hand | show it to the operator; its rules belong in a module's own `.gitignore`; move it away only when they agree |
| `already in the repository, yet the directory has a .git of its own again` | the module was cloned again from upstream over the organization's copy | stop. `git -C /srv/apps status -- KEY` shows what the clone changed. The operator decides which version is right; do not remove anything yourself |
| `KEY has no maludb-os.json` | not a MaluOS module | if the operator says it is their own application: `adopt.py --include KEY` |
| `exists and is PUBLIC` | the named GitHub repository is public | another name, or the operator makes it private on GitHub |
| `exists and already has commits` | the name is taken by a repository with content | another name. If it is this organization's repository from another server, this server should be built with `RESTORE.md`, not set up afresh |
| `gh repo create …: … permission` | the account may not create repositories in that organization | the operator creates an empty private repository there, or grants the permission; then `publish.py --repo` again |
| `git push: … 403` / `Authentication failed` | gh is not signed in, or signed in as another account | the operator runs `gh auth login` in their own terminal |
| `committed, but NOT pushed` | the commit is safe locally; GitHub did not take it | fix the cause (network, sign-in), then `save.py` again |
| `kernel-sync.sh: no kernel at /var/www` | an application server without a kernel | `adopt.py --no-kernel`; the repository then holds the modules only |
| `verify: … is PUBLIC` | someone changed the visibility | tell the operator at once; they make it private; anything that was a secret is changed |
| `verify: tracked file(s) with a secret's name` | a file slipped in before the rule existed | `git -C /srv/apps rm --cached PATH`, add it to the module's `.gitignore`, `save.py`; the value was pushed and must be changed |
