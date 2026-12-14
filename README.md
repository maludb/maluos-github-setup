# maluos-github-setup

Instructions and Claude Code skills that give an organization **its own GitHub repository** for its
MaluOS system.

A MaluOS server is built in steps: the ISO, the kernel with the default applications, the further
applications the organization chooses, and then Claude customizes the applications and integrates them
with each other. Every application under `/srv/apps` starts as a clone of a `github.com/maludb`
repository, and the kernel comes from a package, so that customization has no home of its own. Forking
each source repository is the wrong shape: the work cuts across modules, and the result is one system.

This turns `/srv/apps` into **one private repository** that holds every installed module and the
kernel's code, detached from the source repositories, and keeps it current as modules are added.

> **Status: built, not yet run on a real MaluOS server.** The scripts pass their test on scratch
> directories (42 checks, `tests/local-test.sh`): the import, the secret checks, a module added later
> and a rebuild of a second server. Creating the repository on GitHub through `gh`, the ownership
> change and the scripts' root branches have not been exercised on an installed server yet.

## The steps

1. **Build the server**: the MaluOS ISO, the kernel, the applications. Install Claude Code and sign in.

   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   claude            # then /login
   ```

2. **Give Claude one prompt:**

   ```
   Set up our own GitHub repository for this MaluOS system. Clone
   https://github.com/maludb/maluos-github-setup and follow its SETUP.md.
   ```

   Claude looks at what is installed, asks you to sign in to GitHub in your own terminal
   (`gh auth login`) if you have not, tells you once what it is about to do, asks for the repository's
   name and "Shall I go ahead?". After your yes it creates the repository, imports every module and
   the kernel, pushes, and verifies.

3. **Later, when a module is added** (one you forgot, or a new one):

   ```
   We installed another module. Follow https://github.com/maludb/maluos-github-setup SETUP.md again.
   ```

   or, on the server, `maluos-github-setup /github-add-module`.

4. **While customizing**, work is saved with `/github-save`. `/srv/apps/CLAUDE.md` tells every Claude
   session working there how.

## What the organization's repository looks like

```
/srv/apps  = github.com/YOUR-ORG/maluos-yourname (private)
├── hr/  projects/  helpdesk/  spaces/  doccloud/  …    one directory per installed module
├── kernel/                  a copy of the kernel's code from /var/www, refreshed at every save
├── maluos-modules.json      for each module: the upstream repository and commit it was imported from
├── README.md  CLAUDE.md     the module table; the rules for Claude sessions working here
└── .gitignore               only adopted modules are tracked
```

Each module's history starts with two commits: *the upstream's files exactly as installed*, then *this
server's changes at import*. `git diff` between that first commit and today is everything the
organization changed in that module.

## What changes on the server

- `/srv/apps` and the modules' code become the operator's account's, group `www-data`; the web server
  keeps the access it had. `storage/` and `logs/` are not touched.
- Each module's own `.git` moves to `/srv/apps/.upstream-git/<key>.git`. Nothing is deleted, and no
  file of a running application is modified.
- `/srv/apps/kernel/` appears: a copy of `/var/www` without its secrets, dependencies or uploads.

## What it does not do

- **Store data or secrets.** No database, no `storage/`, no `config/.env`. A save that would add a key,
  a token or a `.env` is refused with the file's name. The repository is created private and the
  scripts refuse a public one.
- **Fork, or follow upstream.** After the import a module belongs to the organization. An upstream fix
  is brought in by hand as a reviewed change; `maluos-modules.json` says which commit to compare with.
- **Catch every password.** A password typed into a tracked source file instead of `config/.env` is not
  recognised. Keep secrets in `config/.env`.

## Rebuilding a server from the repository

`RESTORE.md`: on a new server (ISO, first boot, the same kernel package), `restore.py` makes `/srv/apps`
a working copy of the repository, puts `kernel/` over `/var/www` after a backup, and runs the kernel's
own installer for every module. Data comes from the organization's backups.

## What is in here

| | |
|---|---|
| `SETUP.md` | the runbook the prompt points Claude at: first setup, and adding a module later |
| `RESTORE.md` | the runbook for a new server |
| `bootstrap.sh` | the tools (`git`, `rsync`, `gh`), the scripts installed root-owned, the sudoers rule, the launcher (`--remove` undoes it) |
| `skills/` | `/github-setup`, `/github-add-module`, `/github-save`, `/github-check` (read-only), `/github-restore` |
| `scripts/` | `preflight.py`, `adopt.py`, `publish.py`, `save.py`, `verify.py`, `restore.py`, and the three root scripts `own.sh`, `kernel-sync.sh`, `restore-apply.sh`: every step, usable without Claude |
| `tests/local-test.sh` | the whole path on scratch directories |

MIT licence.
