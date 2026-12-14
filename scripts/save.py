#!/usr/bin/env python3
"""save.py: commit what changed in /srv/apps and in the kernel, and push it.

  save.py -m "what changed"       refresh kernel/ from /var/www, check for secrets, commit, push
  save.py                         the same, with a message made from the modules that changed
  save.py --no-push               commit only
  save.py --no-kernel             do not refresh kernel/ this time

Refuses to commit a secret (the file names are listed, never a value). A module that is installed but not
in the repository is named, and left alone: adopt.py brings it in.
"""
import os, sys
import ghs_lib as L
from ghs_lib import git, say


def main(argv):
    L.not_root()
    if not L.has_repo():
        L.stop(f"no repository at {L.APPS} yet: adopt.py first")
    msg = None; push = True; kernel = True
    a = list(argv)
    while a:
        x = a.pop(0)
        if x == "-m" and a:
            msg = a.pop(0)
        elif x == "--no-push":
            push = False
        elif x == "--no-kernel":
            kernel = False
        else:
            print(__doc__); return 2
    m = L.load_manifest()
    mods, _ = L.scan_disk()
    again = [i["dir"] for i in mods if i["dir"] in m["modules"] and not m["modules"][i["dir"]].get("pending") and i["nested_git"]]
    if again:
        L.stop(f"{', '.join(again)}: in the repository, yet the directory has a .git of its own again (cloned again?). "
               f"Nothing saved. Compare with `git -C {L.APPS} status`, then remove that .git.")
    for i in mods:
        e = m["modules"].get(i["dir"])
        if e and (e.get("version"), e.get("name")) != (i.get("version"), i.get("name")):
            e["version"], e["name"] = i.get("version"), i.get("name")
    if kernel and m.get("kernel") and L.kernel_present():
        c, o, e = L.root_script("kernel-sync.sh")
        if c != 0:
            L.stop(f"kernel-sync.sh: {e or o}")
        m["kernel"]["package_version"] = L.kernel_version()
    L.write_gitignore(m)
    L.save_manifest(m)
    L.write_readme(m)
    L.ensure_identity()
    git("reset", "-q", check=False)
    git("add", "-A")
    bad = L.staged_problems()
    if bad:
        L.refuse_staged(bad, "save")
    changed = [x for x in git("diff", "--cached", "--name-only", "-z").split("\0") if x]
    if changed:
        tops = sorted({x.split("/", 1)[0] for x in changed if "/" in x})
        if kernel and m.get("kernel") and any(x.startswith(L.KDIR + "/") for x in changed):
            m["kernel"]["synced"] = L.now()
            L.save_manifest(m); git("add", "--", L.MANIFEST)
        made = L.commit(msg or ("Save: " + (", ".join(tops) if tops else "repository files")))
        say("ok", f"committed {made[:12]}: {len(changed)} file(s) in {', '.join(tops) or 'the root'}")
    else:
        say("ok", "nothing changed since the last save")
    origin = git("remote", "get-url", "origin", check=False)[1]
    if push and origin:
        c, o, e = git("push", "-q", "origin", "main", check=False)
        if c != 0:
            L.stop(f"committed, but NOT pushed: {e[-500:]}")
        say("ok", f"pushed to {origin}")
    elif push:
        say("WARN", "not on GitHub yet: publish.py --repo OWNER/NAME")
    for i in mods:
        if i["dir"] not in m["modules"]:
            say("note", f"{i['dir']} is installed but not in the repository (adopt.py {i['dir']})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
