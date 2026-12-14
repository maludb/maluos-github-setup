# maluos-github-setup

Gives an organization one private GitHub repository for its MaluOS system: `/srv/apps` (every module)
plus `kernel/` (a copy of `/var/www`), detached from the `maludb` source repositories.

## You were asked to set up (or update) an organization's repository on a MaluOS server

Follow `SETUP.md` from step 1. One confirmation, then everything; scripts only; no secret read or
printed; always private; `STOP`/`FAIL` is a stop. To rebuild a new server from such a repository:
`RESTORE.md`.

## You are developing this repository

- **The repository is `/srv/apps` itself, in place.** Not a copy: what Claude customizes there is what
  gets committed. The cost is that the working tree is the running system, so no script ever runs a
  command that rewrites the working tree on the first server (`adopt.py` builds the import commit with
  a temporary index and `read-tree --prefix`; the test proves the tree is byte for byte unchanged).
  Only `restore.py` checks files out, on a new server.
- **Not a fork, by decision (owner, 2026-12-14).** Clients customize and integrate modules too deeply
  for forks. Each module is imported as two commits (upstream's tree at the installed commit, then the
  server's changes), its `.git` is moved to `.upstream-git/` and `maluos-modules.json` keeps the
  upstream URL and commit. No script fetches from upstream afterwards.
- **The kernel is in the repository, by decision (same day):** a client must be able to reinstall on a
  new server from its own repository. `/var/www` is a package's, so `kernel/` is a one-way copy made by
  `kernel-sync.sh` at every save; `restore-apply.sh kernel` is the only thing that copies it back.
- **The root `.gitignore` is a whitelist** written by `ghs_lib.write_gitignore`: a directory is tracked
  only when it is in the manifest, so an un-adopted module (which still has a `.git`) cannot be added
  by `git add -A`.
- **Secrets:** `ghs_lib.staged_problems` judges only what a commit adds or changes (names, key and
  token patterns, size) and never prints a value; the test greps for that. Upstream's own files are not
  judged. It does not catch a plain password typed into a tracked source file; `SETUP.md` says so.
- **Root surface:** `own.sh`, `kernel-sync.sh`, `restore-apply.sh`, named one by one in the sudoers
  rule. They take no path arguments and honour the `MALUOS_*` overrides only when not root. The Python
  scripts refuse to run as root.
- **Layout facts this depends on** (from `maludb/maluos` and `maludb/maludb-os-core`): modules at
  `/srv/apps/<catalog_key>` with a `maludb-os.json`; the kernel at `/var/www`, package `maludb-os-core`;
  `bin/app_install.php apply <dir>` treats a directory that holds `maludb-os.json` as installed code
  and does the rest; first boot's state in `/var/lib/maluos/firstboot/done`
  (`components.maludb-os-core`: `domain`, `scheme`, `admin_email`, `proxy_address`).
- **Test:** `tests/local-test.sh` (git, rsync, python3, php). Scratch directories only; never sudo,
  never GitHub. `publish.py --repo` (the `gh` path) and the root branches of the three shell scripts
  are not covered by it.
