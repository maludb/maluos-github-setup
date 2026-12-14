# SETUP: give this MaluOS server's system its own GitHub repository

**For Claude Code.** The operator installed MaluOS from the ISO, then the kernel with the default
applications, then the further applications they chose. Each application under `/srv/apps` is a clone of
a `github.com/maludb` repository; the kernel in `/var/www` came from a package. The organization is about
to customize all of it (or already has), and that work needs a home of its own. You are running on that
server, as the operator's account.

The end state: `/srv/apps` is **one private GitHub repository of the organization's**, holding every
installed module and `kernel/` (a copy of `/var/www`). It is not a fork: each module's own `.git` is set
aside and `maluos-modules.json` records the upstream repository and commit it was imported from. The
operator has a short report. The same runbook, run again later, adds a module that was installed since.

## Rules for the whole session

1. **Do the work; do not hand it back.** You get **one** confirmation: a short message saying what you
   are about to do, ending in "Shall I go ahead?". After the yes, run everything to the end without
   another question. Never give the operator a step you can run yourself.
2. **Scripts only.** Every step is one of the scripts under `ROOT/scripts/` (step 2 defines `ROOT`). Do
   not run `git init`, `git add`, `git remote`, `gh repo create`, `chown` or `rm` in `/srv/apps` yourself,
   and never `git clean`, `git reset --hard`, `git checkout -- .` or `git stash` there: **the working tree
   is the running system.** If a script refuses, say what it said and stop. Do not work around it.
3. **Never read, print or copy a secret.** Not a `config/.env`, not anything under
   `/var/lib/maluos/secrets`, not a token. When a script names a file it refused, report the name; do not
   open the file.
4. **Always private.** The repository is created private and is never made public. Never use
   `--remote` with a URL the operator did not give in their own words.
5. **`STOP` and `FAIL` are stops.** Report the line as it is, with the `NOTE` under it.
6. **Nothing is deleted.** The modules' own `.git` directories are moved to `/srv/apps/.upstream-git/`.
   Do not remove that directory.

## Step 1: look, without root

If you have not cloned this repository yet:

```bash
git clone https://github.com/maludb/maluos-github-setup ~/maluos-github-setup
# no git on the machine:
mkdir -p ~/maluos-github-setup && curl -fsSL https://github.com/maludb/maluos-github-setup/archive/refs/heads/main.tar.gz | tar -xz -C ~/maluos-github-setup --strip-components=1
```

```bash
~/maluos-github-setup/scripts/preflight.py --look
```

`NOT MaluOS`: stop; there is nothing under `/srv/apps` to put in a repository.

## Step 2: the bootstrap

`bootstrap.sh` installs `git`, `rsync` and `gh` when one is missing, copies the scripts root-owned to
`/usr/local/share/maluos/claude-plugins/maluos-github-setup`, and installs a sudoers rule that lets
exactly its three root scripts run without a password.

- `--look` said `sudo: no password needed`: run it yourself and say so in one line.

  ```bash
  ~/maluos-github-setup/bootstrap.sh --yes
  ```

- `sudo: needs a password`: you cannot type one. Ask, in two lines, for the operator to run
  `~/maluos-github-setup/bootstrap.sh` in their own terminal and tell you when it is done.

Then, for the rest of the session, use only the installed copy:

```bash
ROOT=/usr/local/share/maluos/claude-plugins/maluos-github-setup
$ROOT/scripts/preflight.py --human
```

## Step 3: read preflight, then one confirmation

| `phase:` | Do |
|---|---|
| `not-maluos` | **stop.** |
| `needs-tools` | the bootstrap did not finish; run it again (step 2) |
| `gh-not-signed-in` | the one thing that is the operator's: ask them to run `gh auth login` **in their own terminal** (GitHub.com, HTTPS, sign in with the browser) with the account that should own the repository, and to say when it is done. The token must not pass through you. Then preflight again. |
| `ready-to-setup` | the confirmation below, then step 4 |
| `not-published` | an earlier session stopped before GitHub: ask only for the repository's name if you do not have it, then `publish.py` (step 4) |
| `modules-to-add` | the repository exists and a module was installed since: tell the operator which, in one line, then `adopt.py` and `save.py` (step 5). No confirmation needed: this is what they asked for. |
| `unsaved-changes` | `save.py` (step 5) |
| `up-to-date` | already done: `verify.py`, the report, stop |

**The confirmation** (`ready-to-setup`). Run `$ROOT/scripts/adopt.py --plan` first, then write one short
message from it and from preflight:

- the modules that will go in (the `adopt` lines), and that the kernel goes in as `kernel/`;
- any directory that will be **left out** (the `skip` lines: no `maludb-os.json`), asking whether one of
  them is the organization's own application and should go in too;
- where it goes: preflight's `propose:` name, **private**, under the signed-in account, or under one of
  the organizations preflight lists if the operator prefers. This is the one thing to ask: the
  repository's owner and name;
- what changes on the server: `/srv/apps` and the modules' code become the operator's account's (group
  `www-data`, the web server keeps the access it had); each module's `.git` moves to
  `/srv/apps/.upstream-git/`; no file of the running applications is modified;
- "Shall I go ahead?"

## Step 4: the setup

```bash
$ROOT/scripts/adopt.py                       # add: --include DIR for each left-out directory the operator wants
$ROOT/scripts/publish.py --repo OWNER/NAME
$ROOT/scripts/verify.py
```

- `adopt.py` creates the repository, imports each module (the upstream's files as one commit, this
  server's changes as the next), copies the kernel, writes `maluos-modules.json`, `README.md` and a
  block in `/srv/apps/CLAUDE.md`. Safe to run again: it continues where it stopped.
- `STOP … must not go into the repository` (exit 3): files that hold or look like secrets. Report the
  names. A real secret goes in that module's `.gitignore`; you may add that line yourself and run
  `adopt.py` again. Whether a file is **not** a secret (a fixture, a public certificate) is the
  operator's call: ask, and only then add its path to `/srv/apps/.maluos-secrets-allow`.
- `publish.py` creates the private repository and pushes. `exists and is PUBLIC` or `already has
  commits`: stop and ask for another name.
- `verify.py`: every line `PASS`, or a `WARN` you can explain.

## Step 5: a module installed later, and saving work

```bash
$ROOT/scripts/adopt.py            # every installed module that is not in the repository yet; or: adopt.py KEY
$ROOT/scripts/save.py -m "Add the doccloud module"
$ROOT/scripts/verify.py
```

`save.py` is also how any later work is kept: it refreshes `kernel/` from `/var/www`, checks for
secrets, commits and pushes.

## Step 6: the report

A few lines, no more:

- the repository's URL, and that it is private;
- the modules in it, and anything left out;
- that work is saved with `/github-save` (or `save.py -m "…"`), that `/srv/apps/CLAUDE.md` now tells any
  Claude session working there how, and that a module installed later is added with `/github-add-module`;
- that the repository holds **code, not data**: databases, `storage/` and each `config/.env` are the
  organization's backups to keep. A new server is rebuilt from the repository with `RESTORE.md`;
- one caution, when `adopt.py` reported local changes at import: those files were committed as they
  were. If a password was ever typed into a tracked source file rather than `config/.env`, it is now in
  the repository; the check catches keys and tokens, not every password.
