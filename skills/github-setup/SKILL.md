---
name: github-setup
description: Give this MaluOS server's system its own private GitHub repository - /srv/apps becomes one repository holding every installed module and a copy of the kernel, detached from the maludb source repositories (not forks) - or bring an existing one up to date. Use when the operator says "set up our GitHub repository", "put our MaluOS system in our own repo", "we need our own repository for the customized modules", or after the applications were installed and before customizing them.
---

# The organization's repository

Follow `${CLAUDE_PLUGIN_ROOT}/SETUP.md` exactly, from step 3 when this plugin is already installed under
`/usr/local/share/maluos/claude-plugins/maluos-github-setup` (then `ROOT=${CLAUDE_PLUGIN_ROOT}`), from
step 1 otherwise.

The rules that matter most:

- One confirmation, then run to the end. The only things to ask are the repository's owner and name,
  and whether a left-out directory is the organization's own application.
- Scripts only. In `/srv/apps` the working tree is the running system: never `git clean`, `git reset
  --hard`, `git checkout -- .`, `git stash`, and no `git add` or `rm` of your own.
- Never open a file a script refused as a secret; report its name.
- Private, always. `gh auth login` is the operator's, in their own terminal.

When a script stops, `references/troubleshooting.md` says what each message means.
