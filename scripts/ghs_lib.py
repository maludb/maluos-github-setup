"""maluos-github-setup: what every script shares.

The client's repository is /srv/apps itself: one git repository whose top-level directories are the
installed modules (each was a clone of github.com/maludb/maludb-os-<key>; its own .git is set aside)
and kernel/, a copy of the kernel's code in /var/www. maluos-modules.json records where each came from.

Paths can be overridden by environment for the test (tests/local-test.sh); under sudo the environment
is reset, so the root scripts always work on the real paths.
"""
import fnmatch, json, os, re, subprocess, sys, time

APPS = os.environ.get("MALUOS_APPS_DIR", "/srv/apps").rstrip("/")
KERNEL = os.environ.get("MALUOS_KERNEL_DIR", "/var/www").rstrip("/")
DONE = os.environ.get("MALUOS_FIRSTBOOT_DONE", "/var/lib/maluos/firstboot/done")
TEST = os.environ.get("MALUOS_GHS_TEST") == "1"
HERE = os.path.dirname(os.path.abspath(__file__))

MANIFEST = "maluos-modules.json"
SCHEMA = "maluos-github-setup.modules/1"
KDIR = "kernel"                      # the kernel's copy inside the repository
BACKUP = ".upstream-git"             # the modules' own .git directories, set aside (ignored)
ALLOW = ".maluos-secrets-allow"      # path globs the secret check lets through (tracked, the client's)
KERNEL_PACKAGE = "maludb-os-core"
MARK = "# managed by maluos-github-setup"
KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
BIG = 95 * 1024 * 1024               # GitHub refuses a file over 100 MB

# A file with one of these names never goes in, whatever it holds.
SECRET_NAMES = [".env", ".env.*", "*.env", ".pgpass", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "*.p12", "*.pfx",
                "*.keystore", "db-admin.txt", "credentials.json", ".netrc", ".npmrc", "*.env.bak*"]
SECRET_NAME_OK = [".env.example", ".env.sample", ".env.dist", ".env.template", "*.example.env", "example.env"]
# A file holding one of these never goes in (POSIX ERE, for git grep).
SECRET_CONTENT = ("-----BEGIN [A-Z ]*PRIVATE KEY-----"
                  "|gh[pousr]_[A-Za-z0-9]{36}"
                  "|github_pat_[A-Za-z0-9_]{60,}"
                  "|sk-ant-[A-Za-z0-9_-]{24,}"
                  "|AKIA[0-9A-Z]{16}"
                  "|xox[abprs]-[A-Za-z0-9-]{20,}")


def say(status, what, note=None):
    print(f"{status:<5} {what}")
    if note:
        print(f"      NOTE {note}")


def stop(msg, code=1):
    print(f"STOP  {msg}", file=sys.stderr)
    sys.exit(code)


def not_root():
    if os.geteuid() == 0:
        stop("run this as the operator account, not as root: the repository belongs to the operator")


def run(cmd, cwd=None, env=None, check=False, input=None):
    """-> (returncode, stdout stripped, stderr stripped). Never a shell."""
    e = dict(os.environ)
    e.setdefault("GIT_TERMINAL_PROMPT", "0")
    if env:
        e.update(env)
    try:
        r = subprocess.run(cmd, cwd=cwd, env=e, input=input, capture_output=True, text=True, errors="replace")
    except FileNotFoundError:
        return 127, "", f"{cmd[0]}: not installed"
    if check and r.returncode != 0:
        stop(f"{' '.join(cmd[:4])}…: {r.stderr.strip()[-600:] or r.stdout.strip()[-600:]}")
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def git(*args, cwd=None, env=None, check=True, input=None):
    c, o, e = run(["git", *args], cwd=cwd or APPS, env=env, check=check, input=input)
    return o if check else (c, o, e)


def root_script(name, *args):
    """One of the root scripts (own.sh, kernel-sync.sh, restore-apply.sh): through sudo, which the
    sudoers rule of bootstrap.sh lets through without a password; directly in the test."""
    path = os.path.join(HERE, name)
    cmd = [path, *args] if TEST else ["sudo", "-n", path, *args]
    c, o, e = run(cmd)
    if c != 0 and not TEST and "password is required" in e:
        stop(f"sudo asks for a password for {path}: the operator runs bootstrap.sh once in their own terminal "
             f"(it installs the rule that lets exactly these scripts run as root)")
    return c, o, e


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ---- what is on the disk ------------------------------------------------------------------------------------------

def has_repo():
    return os.path.isdir(os.path.join(APPS, ".git"))


def module_info(name):
    """One directory of /srv/apps as the scripts see it."""
    d = os.path.join(APPS, name)
    info = {"dir": name, "is_module": False, "nested_git": os.path.isdir(os.path.join(d, ".git")),
            "mine": os.stat(d).st_uid == os.geteuid()}
    try:
        m = json.load(open(os.path.join(d, "maludb-os.json")))
        info.update(is_module=True, catalog_key=m.get("catalog_key"), name=m.get("name"), version=m.get("version"))
    except (OSError, ValueError):
        pass
    if info["nested_git"]:
        g = lambda *a: run(["git", "-c", f"safe.directory={d}", "-C", d, *a])
        c, head, _ = g("rev-parse", "HEAD")
        info["commit"] = head if c == 0 else None
        info["origin"] = g("remote", "get-url", "origin")[1] or None
        info["ref"] = g("describe", "--tags", "--always")[1] or None
        c, st, _ = g("status", "--porcelain")
        info["changed"] = len(st.splitlines()) if c == 0 and st else 0
    return info


def scan_disk():
    """-> (modules, others): the directories of /srv/apps that hold a maludb-os.json, and the rest."""
    mods, others = [], []
    if not os.path.isdir(APPS):
        return mods, others
    for name in sorted(os.listdir(APPS)):
        if name.startswith(".") or name == KDIR or not os.path.isdir(os.path.join(APPS, name)) \
                or os.path.islink(os.path.join(APPS, name)):
            continue
        info = module_info(name)
        (mods if info["is_module"] else others).append(info)
    return mods, others


def kernel_present():
    return os.path.isfile(os.path.join(KERNEL, "bin", "app_install.php"))


def kernel_version():
    c, o, _ = run(["dpkg-query", "-W", "-f=${Version}", KERNEL_PACKAGE])
    return o if c == 0 and o else None


# ---- the manifest and the files at the repository's root ----------------------------------------------------------

def load_manifest():
    try:
        m = json.load(open(os.path.join(APPS, MANIFEST)))
    except OSError:
        return {"schema": SCHEMA, "created": now(), "kernel": None, "modules": {}}
    except ValueError as e:
        stop(f"{APPS}/{MANIFEST} is not valid JSON ({e}); fix it or restore it with git before anything else")
    if m.get("schema") != SCHEMA:
        stop(f"{APPS}/{MANIFEST} has schema {m.get('schema')!r}; this version knows {SCHEMA}")
    m.setdefault("modules", {})
    return m


def save_manifest(m):
    with open(os.path.join(APPS, MANIFEST), "w") as fh:
        json.dump(m, fh, indent=2, sort_keys=False)
        fh.write("\n")


def write_gitignore(m):
    """A whitelist: nothing at the top of /srv/apps is tracked unless it is named here, so a module that
    has not been adopted (it still has a .git of its own) can never be added by accident."""
    path = os.path.join(APPS, ".gitignore")
    if os.path.exists(path) and MARK not in open(path).read():
        stop(f"{path} exists and is not this tool's; move it away first (its rules can go in a module's own .gitignore)")
    lines = [MARK + ": do not edit. Only what is named below is tracked;",
             "# adopt.py adds a line when a module joins the repository. A module's own rules stay in its own .gitignore.",
             "/*", "!/.gitignore", f"!/{MANIFEST}", "!/README.md", "!/CLAUDE.md", f"!/{ALLOW}"]
    if m.get("kernel"):
        lines.append(f"!/{KDIR}/")
    lines += [f"!/{k}/" for k in sorted(m["modules"])]
    lines += ["", "# never, in any module", ".env", ".env.*", "!.env.example", "!.env.sample", "!.env.dist", "!.env.template",
              "*.env.bak*", ".pgpass", "claude-log/", ".claude/settings.local.json", ".DS_Store", "__pycache__/", "*.pyc", ""]
    with open(path, "w") as fh:
        fh.write("\n".join(lines))


CLAUDE_BLOCK = """<!-- maluos-github-setup: begin (managed; edit outside this block) -->
## This directory is the organization's own repository

`/srv/apps` is one git repository: every installed MaluOS module is a top-level directory, and `kernel/`
is a copy of the kernel's code from `/var/www`. It is **not** a fork of the `maludb` repositories: the
modules were imported once and are this organization's from then on. `maluos-modules.json` records the
upstream repository and commit each module was imported from.

- **Save work** after each finished change:
  `/usr/local/share/maluos/claude-plugins/maluos-github-setup/scripts/save.py -m "what changed"`.
  It refreshes `kernel/` from `/var/www`, checks for secrets, commits and pushes. Do not `git add` by
  hand at the top level, and never use `git add -f`.
- **A module installed later** is not tracked until it is adopted: `…/scripts/adopt.py KEY`, then save.
- `…/scripts/verify.py` says whether the repository is whole; `maluos-github-setup` starts Claude Code
  with the skills loaded (`/github-save`, `/github-add-module`, `/github-check`).
- **Edit the kernel in `/var/www`**, never in `kernel/`: the copy is overwritten at every save.
- **Secrets stay out.** `config/.env`, keys and tokens are refused by the save. A value that must be
  shared goes in the module's `.env.example` as a placeholder.
- **Do not run** `git clean`, `git checkout -- .`, `git reset --hard` or `git stash` here: the working
  tree is the running system.
- Never re-clone a module from `github.com/maludb` over its directory; that would discard the
  organization's changes. Upstream fixes are brought in by hand, as a reviewed change.
<!-- maluos-github-setup: end -->
"""


def write_claude_md():
    path = os.path.join(APPS, "CLAUDE.md")
    old = open(path).read() if os.path.exists(path) else "# MaluOS applications\n\n"
    b, e = "<!-- maluos-github-setup: begin", "<!-- maluos-github-setup: end -->"
    if b in old and e in old:
        new = old[:old.index(b)] + CLAUDE_BLOCK.rstrip("\n") + old[old.index(e) + len(e):]
    else:
        new = old.rstrip("\n") + "\n\n" + CLAUDE_BLOCK
    if new != old:
        open(path, "w").write(new)


def write_readme(m):
    """README.md at the root: written only while it is this tool's (the marker on its last line)."""
    path = os.path.join(APPS, "README.md")
    tail = "<!-- " + MARK[2:] + ": this file is rewritten at every save until this line is removed -->"
    if os.path.exists(path) and tail not in open(path).read():
        return
    rows = []
    for k in sorted(m["modules"]):
        e = m["modules"][k]
        up = e.get("upstream") or {}
        src = f"{up.get('url')} at `{(up.get('commit') or '')[:12]}`" if up.get("url") else "no upstream record"
        rows.append(f"| `{k}/` | {e.get('name') or k} | {e.get('version') or ''} | {src} | {e.get('adopted', '')[:10]} |")
    k = m.get("kernel") or {}
    text = ["# MaluOS: this organization's system", "",
            "The MaluOS modules installed on this organization's server, with its own changes, in one repository.",
            "Kept by [maluos-github-setup](https://github.com/maludb/maluos-github-setup); the working copy is",
            "`/srv/apps` on the server. To rebuild a server from this repository, see that project's `RESTORE.md`.", "",
            "| directory | module | version | imported from | on |", "|---|---|---|---|---|", *rows, ""]
    if k:
        text += [f"`{KDIR}/` is the kernel's code (`/var/www`), package `{KERNEL_PACKAGE}` "
                 f"{k.get('package_version') or 'version unknown'}, copied at every save.", ""]
    text += [tail, ""]
    open(path, "w").write("\n".join(text))


def ensure_identity():
    """A commit needs a name and an address; when git has none, take GitHub's, else the account's."""
    if git("config", "user.email", check=False)[1] and git("config", "user.name", check=False)[1]:
        return
    c, o, _ = run(["gh", "api", "user", "--jq", '[.login, (.name // .login), (.id|tostring)] | @tsv'])
    if c == 0 and o.count("\t") == 2:
        login, name, uid = o.split("\t")
        git("config", "user.name", name)
        git("config", "user.email", f"{uid}+{login}@users.noreply.github.com")
    else:
        import getpass, socket
        git("config", "user.name", getpass.getuser())
        git("config", "user.email", f"{getpass.getuser()}@{socket.gethostname()}")


# ---- the secret check ---------------------------------------------------------------------------------------------

def _allowed():
    try:
        return [l.strip() for l in open(os.path.join(APPS, ALLOW)) if l.strip() and not l.startswith("#")]
    except OSError:
        return []


def secret_name(path):
    base = os.path.basename(path)
    if any(fnmatch.fnmatch(base, p) for p in SECRET_NAME_OK):
        return False
    return any(fnmatch.fnmatch(base, p) for p in SECRET_NAMES)


def staged_problems():
    """What is staged and must not be committed -> [(path, why)]. Names only; a value is never printed.
    Only what this commit adds or changes is read, so upstream's own files are not judged again."""
    out = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    files = [f for f in out.split("\0") if f]
    allow = _allowed()
    ok = lambda f: any(fnmatch.fnmatch(f, p) for p in allow)
    bad = [(f, "a file of this name holds secrets") for f in files if secret_name(f) and not ok(f)]
    named = {f for f, _ in bad}
    rest = [f for f in files if f not in named and not ok(f)]
    for i in range(0, len(rest), 200):
        c, o, _ = git("grep", "--cached", "-I", "-l", "-z", "-E", "-e", SECRET_CONTENT, "--", *[":(literal)" + f for f in rest[i:i + 200]], check=False)
        bad += [(f, "holds a private key or an access token") for f in o.split("\0") if f]
    for i in range(0, len(rest), 200):
        o = git("ls-files", "--cached", "-s", "-z", "--", *[":(literal)" + f for f in rest[i:i + 200]])
        shas = {}
        for rec in o.split("\0"):
            if rec:
                meta, path = rec.split("\t", 1)
                shas[meta.split()[1]] = path
        if shas:
            sizes = git("cat-file", "--batch-check=%(objectname) %(objectsize)", input="\n".join(shas) + "\n")
            for line in sizes.splitlines():
                sha, size = line.split()[:2]
                if size.isdigit() and int(size) > BIG:
                    bad.append((shas[sha], f"{int(size) // 1048576} MB: GitHub refuses a file over 100 MB"))
    return bad


def refuse_staged(bad, where):
    print(f"STOP  {where}: {len(bad)} file(s) must not go into the repository; nothing was committed", file=sys.stderr)
    for f, why in bad[:40]:
        print(f"      {f}: {why}", file=sys.stderr)
    if len(bad) > 40:
        print(f"      … and {len(bad) - 40} more", file=sys.stderr)
    print(f"      NOTE a secret: add the path to the module's own .gitignore (and move the value to config/.env).\n"
          f"      NOTE not a secret (a test fixture, a public certificate): add the path to {APPS}/{ALLOW}, one glob per line.\n"
          f"      NOTE then run the same command again.", file=sys.stderr)
    git("reset", "-q")
    sys.exit(3)


def commit(message):
    """Commit what is staged, when anything is. -> the commit or None."""
    if git("diff", "--cached", "--quiet", check=False)[0] == 0:
        return None
    git("commit", "-q", "--no-verify", "-m", message)
    return git("rev-parse", "HEAD")
