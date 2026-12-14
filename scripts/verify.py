#!/usr/bin/env python3
"""verify.py: is the organization's repository whole? Read-only. PASS / WARN / FAIL lines; exit 1 on a FAIL.

  verify.py              everything, including GitHub (visibility, what is pushed)
  verify.py --local      without GitHub
"""
import json, os, sys
import ghs_lib as L
from ghs_lib import git, say


def main(argv):
    L.not_root()
    fail = 0
    def F(what, note=None):
        nonlocal fail; fail += 1; say("FAIL", what, note)
    if not L.has_repo():
        F(f"no repository at {L.APPS}", "adopt.py creates it"); return 1
    m = L.load_manifest()
    mods, _ = L.scan_disk()
    on_disk = {i["dir"]: i for i in mods}
    say("PASS", f"repository at {L.APPS}, {len(m['modules'])} module(s) recorded in {L.MANIFEST}")
    tracked_tops = set(filter(None, git("ls-tree", "--name-only", "HEAD").splitlines()))
    for k, e in sorted(m["modules"].items()):
        d = os.path.join(L.APPS, k)
        if e.get("pending"):
            F(f"{k}: its import did not finish", "adopt.py finishes it")
        elif not os.path.isdir(d):
            say("WARN", f"{k}: in the repository, its directory is gone from this server")
        elif os.path.isdir(os.path.join(d, ".git")):
            F(f"{k}: has a .git of its own again", "it was cloned again over the organization's copy; compare, then remove that .git")
        elif k not in tracked_tops:
            F(f"{k}: recorded, but no file of it is committed")
        else:
            up = e.get("upstream") or {}
            say("PASS", f"{k}: tracked" + (f" (from {up['url']} at {up['commit'][:12]})" if up.get("commit") else " (no upstream record)"))
    for k in sorted(set(on_disk) - set(m["modules"])):
        say("WARN", f"{k}: installed, NOT in the repository", f"adopt.py {k}")
    if m.get("kernel"):
        if os.path.isdir(os.path.join(L.APPS, L.KDIR)) and L.KDIR in tracked_tops:
            now_v = L.kernel_version()
            say("PASS", f"kernel: tracked in {L.KDIR}/ ({L.KERNEL_PACKAGE} {m['kernel'].get('package_version') or 'version unknown'})")
            if now_v and now_v != m["kernel"].get("package_version"):
                say("WARN", f"kernel: the package is now {now_v}; the repository has {m['kernel'].get('package_version')}", "save.py refreshes it")
        else:
            F("kernel: recorded, but kernel/ is not committed", "save.py")
    else:
        say("WARN", "kernel: not in the repository", "adopt.py adds it when /var/www holds a kernel")
    names = [f for f in git("ls-files", "-z").split("\0") if f and L.secret_name(f)]
    allow = L._allowed()
    import fnmatch
    names = [f for f in names if not any(fnmatch.fnmatch(f, p) for p in allow)]
    if names:
        F(f"{len(names)} tracked file(s) with a secret's name: " + ", ".join(names[:8]) + (" …" if len(names) > 8 else ""),
          "git rm --cached the file, add it to the module's .gitignore, save; a value that was pushed must be changed, not only removed")
    else:
        say("PASS", "no tracked file has a secret's name")
    st = git("status", "--porcelain")
    n = len(st.splitlines()) if st else 0
    say("PASS" if n == 0 else "WARN", "nothing uncommitted" if n == 0 else f"{n} change(s) not committed", None if n == 0 else "save.py")
    origin = git("remote", "get-url", "origin", check=False)[1]
    if not origin:
        say("WARN", "not on GitHub yet", "publish.py --repo OWNER/NAME")
    elif "--local" not in argv:
        c, o, e = git("ls-remote", "origin", "refs/heads/main", check=False)
        head = git("rev-parse", "HEAD")
        if c != 0:
            F(f"{origin} does not answer: {e[-200:]}")
        elif o.split("\t")[0] == head:
            say("PASS", f"{origin} has this server's last commit ({head[:12]})")
        else:
            say("WARN", f"{origin} is not at this server's last commit", "save.py pushes")
        if "github.com" in origin:
            slug = origin.split("github.com", 1)[1].lstrip("/:").removesuffix(".git")
            c, o, e = L.run(["gh", "repo", "view", slug, "--json", "isPrivate"])
            if c == 0 and not json.loads(o)["isPrivate"]:
                F(f"{slug} is PUBLIC", "make it private on GitHub now: it holds the organization's system")
            elif c == 0:
                say("PASS", f"{slug} is private")
            else:
                say("WARN", f"could not read {slug}'s visibility (gh: {e[-120:]})")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
