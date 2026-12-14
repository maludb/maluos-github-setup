# RESTORE: rebuild a MaluOS server from the organization's repository

**For Claude Code.** The organization has a repository made by `maluos-github-setup` (its
`maluos-modules.json` says so) and a **new server**. You are running on the new server, as the operator's
account. The end state: the new server runs the organization's modules and kernel code, and `/srv/apps`
is a working copy of the repository, ready for `save.py`.

> **Status: the scripts pass their test on scratch directories with a stand-in for the kernel's
> installer. This path has not been run on a real MaluOS server yet.** Run `--plan` first and read it.

## What must be true first (the operator's, not yours)

1. The server is installed from the MaluOS ISO and first boot has finished: the kernel is provisioned
   (`/var/www`, `/var/lib/maluos/firstboot/done`). The default applications first boot installs may be
   present; they are taken over, not reinstalled.
2. The kernel package is the version the repository records (`--plan` prints both).
3. Claude Code is installed and signed in; `gh auth login` was run by the operator in their own terminal
   with an account that can read the repository.

## Rules

The rules of `SETUP.md` apply: scripts only, never read a secret, `STOP` and `FAIL` are stops, one
confirmation. And: **no data is restored.** Databases, `storage/` and secrets come from the
organization's backups; that is not this runbook.

## Steps

```bash
git clone https://github.com/maludb/maluos-github-setup ~/maluos-github-setup
~/maluos-github-setup/bootstrap.sh --yes          # or the operator runs it, when sudo needs a password
ROOT=/usr/local/share/maluos/claude-plugins/maluos-github-setup
$ROOT/scripts/restore.py --repo OWNER/NAME --plan
```

Read the plan, then one confirmation: the modules that are already here and will get the organization's
code, the modules that will be installed, the kernel line, and "Shall I go ahead?".

- `STOP the kernel package here is X, the repository's kernel/ was copied from Y`: the operator decides.
  Installing package Y is the clean answer; `--force-kernel` puts the organization's kernel files over a
  different package version and can break the kernel; `--no-kernel` keeps the package's kernel and
  loses the organization's kernel changes. Say this and ask.

```bash
$ROOT/scripts/restore.py --repo OWNER/NAME
$ROOT/scripts/verify.py
```

What it does, in order: `/srv/apps` becomes a working copy of the repository (an application already
installed keeps its `config/.env`, `vendor/`, `storage/`; its own `.git` moves to
`/srv/apps/.upstream-git/`); `kernel/` is copied over `/var/www` after a copy of what was there is put
in `/var/backups/maluos-github-setup/`; then the kernel's installer (`bin/app_install.php apply`) runs
for every module with this office's domain, scheme and administrator, HR first. The installer creates
what is missing and is safe to repeat.

- A module's `FAIL … the installer stopped`: report its note. The code is in place; after the cause is
  fixed, `sudo $ROOT/scripts/restore-apply.sh app KEY` runs that module again.
- After the kernel line: new kernel migrations and a changed front end are the kernel's own steps,
  `sudo maluctl provision --force`. Say so; run it only if the operator agrees.

## The report

The modules installed and any that failed; where the kernel's previous files are; that the proxy needs
the applications' names (`maluctl app names`); that data comes from backups; and that from now on this
server saves with `save.py` like the first one.
