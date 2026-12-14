#!/usr/bin/env python3
"""preflight.py: what is on this machine and what the next step is. Read-only, no root.

  preflight.py --look      before the bootstrap: is this a MaluOS server, is there anything to put in a repository
  preflight.py --human     the state and the next step (the default)
  preflight.py --report    the same, for /github-check
  preflight.py --json

phase:
  not-maluos          no /srv/apps, or nothing in it
  needs-tools         git, rsync or gh is missing: bootstrap.sh installs them
  gh-not-signed-in    the operator runs `gh auth login` in their own terminal
  ready-to-setup      no repository yet: the confirmation, then adopt.py and publish.py
  not-published       the repository exists and has no GitHub repository: publish.py
  modules-to-add      a module was installed since: adopt.py, then save.py
  unsaved-changes     there are changes that are not committed or not pushed: save.py
  up-to-date          nothing to do
"""
import json, os, shutil, socket, sys
import ghs_lib as L


def gh_state():
    if not shutil.which("gh"):
        return {"installed": False}
    c, o, _ = L.run(["gh", "api", "user", "--jq", ".login"])
    if c != 0:
        return {"installed": True, "signed_in": False}
    c2, orgs, _ = L.run(["gh", "api", "user/orgs", "--jq", ".[].login"])
    return {"installed": True, "signed_in": True, "login": o, "orgs": orgs.split() if c2 == 0 else []}


def state():
    s = {"apps_dir": L.APPS, "exists": os.path.isdir(L.APPS), "repo": L.has_repo(), "phase": None}
    mods, others = L.scan_disk()
    m = L.load_manifest() if s["repo"] or os.path.exists(os.path.join(L.APPS, L.MANIFEST)) else {"modules": {}, "kernel": None}
    s["modules"] = [{**i, "adopted": i["dir"] in m["modules"] and not m["modules"][i["dir"]].get("pending")} for i in mods]
    s["others"] = [{**i, "adopted": i["dir"] in m["modules"]} for i in others]
    s["missing"] = sorted(k for k in m["modules"] if not os.path.isdir(os.path.join(L.APPS, k)))
    s["kernel"] = {"present": L.kernel_present(), "path": L.KERNEL, "package_version": L.kernel_version(), "tracked": bool(m.get("kernel"))}
    s["tools"] = {t: bool(shutil.which(t)) for t in ("git", "rsync", "gh")}
    s["sudo"] = "no password needed" if L.TEST or L.run(["sudo", "-n", "true"])[0] == 0 else "needs a password"
    s["owner_ok"] = s["exists"] and os.stat(L.APPS).st_uid == os.geteuid() and all(i["mine"] for i in mods)
    s["gh"] = gh_state()
    s["origin"] = None; s["unsaved"] = 0; s["unpushed"] = None
    if s["repo"]:
        s["origin"] = L.git("remote", "get-url", "origin", check=False)[1] or None
        st = L.git("status", "--porcelain", check=False)[1]
        s["unsaved"] = len(st.splitlines()) if st else 0
        if s["origin"]:
            c, o, _ = L.git("rev-list", "--count", "origin/main..HEAD", check=False)
            s["unpushed"] = int(o) if c == 0 and o.isdigit() else None
    login = (s["gh"].get("login") or "OWNER")
    host = socket.gethostname().split('.')[0].lower()
    s["proposed_repo"] = f"{login}/{host if host.startswith('maluos') else 'maluos-' + host}"
    to_add = [i["dir"] for i in s["modules"] if not i["adopted"]]
    s["to_add"] = to_add
    if not s["exists"] or not (mods or others):
        s["phase"] = "not-maluos"
    elif not all(s["tools"].values()):
        s["phase"] = "needs-tools"
    elif not s["repo"]:
        s["phase"] = "ready-to-setup" if s["gh"].get("signed_in") else "gh-not-signed-in"
    elif to_add:
        s["phase"] = "modules-to-add"
    elif not s["origin"]:
        s["phase"] = "not-published" if s["gh"].get("signed_in") else "gh-not-signed-in"
    elif s["unsaved"] or s["unpushed"]:
        s["phase"] = "unsaved-changes"
    else:
        s["phase"] = "up-to-date"
    return s


NEXT = {
    "not-maluos": "nothing to do here: this machine has no MaluOS application under /srv/apps",
    "needs-tools": "bootstrap.sh installs what is missing",
    "gh-not-signed-in": "the operator runs `gh auth login` in their own terminal (GitHub.com, HTTPS, the browser), then says so",
    "ready-to-setup": "one confirmation, then adopt.py and publish.py --repo OWNER/NAME",
    "not-published": "publish.py --repo OWNER/NAME",
    "modules-to-add": "adopt.py, then save.py",
    "unsaved-changes": "save.py -m '…'",
    "up-to-date": "nothing",
}


def human(s, look=False):
    print(f"apps:    {s['apps_dir']}" + ("" if s["exists"] else "  (missing)"))
    if s["phase"] == "not-maluos":
        print("NOT MaluOS: no application under /srv/apps"); print(f"phase:   {s['phase']}"); return
    print(f"sudo:    {s['sudo']}")
    print("tools:   " + ", ".join(f"{t} {'ok' if ok else 'MISSING'}" for t, ok in s["tools"].items()))
    g = s["gh"]
    print("github:  " + ("gh is not installed" if not g.get("installed") else "not signed in" if not g.get("signed_in")
                         else f"signed in as {g['login']}" + (f"; organizations: {', '.join(g['orgs'])}" if g.get("orgs") else "")))
    print(f"repo:    " + (f"{s['apps_dir']} -> {s['origin'] or 'not on GitHub yet'}" if s["repo"] else "none yet"))
    k = s["kernel"]
    print(f"kernel:  " + (f"{k['path']} ({L.KERNEL_PACKAGE} {k['package_version'] or 'version unknown'})" + (", in the repository" if k["tracked"] else ", not in the repository")
                          if k["present"] else f"none at {k['path']}"))
    print("modules:")
    for i in s["modules"]:
        where = "in the repository" if i["adopted"] else "NOT in the repository"
        src = f"{i.get('origin') or 'local repository'} at {(i.get('commit') or '?')[:12]}, {i.get('changed', 0)} local change(s)" if i["nested_git"] else ""
        print(f"  {i['dir']:<28} {where:<22} {src}")
    for i in s["others"]:
        print(f"  {i['dir']:<28} " + ("in the repository" if i["adopted"] else "not a MaluOS module (no maludb-os.json): left out unless you ask"))
    for k in s["missing"]:
        print(f"  {k:<28} in the repository, but its directory is gone from this server")
    if s["repo"]:
        print(f"changes: {s['unsaved']} not committed" + (f", {s['unpushed']} commit(s) not pushed" if s["unpushed"] else ""))
    if not s["repo"]:
        print(f"propose: {s['proposed_repo']} (private)")
    print(f"phase:   {s['phase']}")
    print(f"next:    {NEXT[s['phase']]}")


def main(argv):
    L.not_root()
    s = state()
    if "--json" in argv:
        print(json.dumps(s, indent=1)); return 0
    human(s, look="--look" in argv)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
