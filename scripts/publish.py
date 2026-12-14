#!/usr/bin/env python3
"""publish.py: give the repository at /srv/apps its place on GitHub and push it.

  publish.py --repo OWNER/NAME     create the private repository OWNER/NAME (or use it when it exists, is private
                                   and is empty), make it the origin, push main
  publish.py                       the origin is already set: push
  publish.py --remote URL          another git host: make URL the origin and push (no gh needed)

Always private. Refuses a public repository, a repository that already has commits of its own, and any
repository a module was imported from.
"""
import json, re, sys
import ghs_lib as L
from ghs_lib import git, say


def main(argv):
    L.not_root()
    if not L.has_repo():
        L.stop(f"no repository at {L.APPS} yet: adopt.py first")
    repo = remote = None
    a = list(argv)
    while a:
        x = a.pop(0)
        if x == "--repo" and a:
            repo = a.pop(0)
        elif x == "--remote" and a:
            remote = a.pop(0)
        else:
            print(__doc__); return 2
    m = L.load_manifest()
    origin = git("remote", "get-url", "origin", check=False)[1] or None
    norm = lambda u: re.sub(r"(\.git)?/*$", "", (u or "").lower())
    upstreams = {norm((e.get("upstream") or {}).get("url")) for e in m["modules"].values()} - {""}
    if repo:
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$", repo):
            L.stop("--repo is OWNER/NAME")
        url = f"https://github.com/{repo}.git"
        if norm(url) in upstreams:
            L.stop(f"{repo} is the repository a module was imported from; the organization's repository is a new one")
        if origin and norm(origin) != norm(url):
            L.stop(f"the origin is already {origin}; not changing it to {url}")
        c, o, e = L.run(["gh", "repo", "view", repo, "--json", "isPrivate,isEmpty,url"])
        if c == 0:
            v = json.loads(o)
            if not v["isPrivate"]:
                L.stop(f"{repo} exists and is PUBLIC: the organization's system does not go into a public repository. "
                       f"Make it private on GitHub, or choose another name.")
            if not v["isEmpty"] and not origin:
                L.stop(f"{repo} exists and already has commits; choose a new name (to rebuild a server from it, see RESTORE.md)")
            say("ok", f"{repo} exists, private" + (", empty" if v["isEmpty"] else ""))
        elif "Could not resolve" in e or "not found" in e.lower():
            desc = "This organization's MaluOS system: the installed modules and the kernel, with its own changes"
            c, o, e = L.run(["gh", "repo", "create", repo, "--private", "--description", desc])
            if c != 0:
                L.stop(f"gh repo create {repo}: {e}")
            say("ok", f"{repo} created on GitHub, private")
        else:
            L.stop(f"gh repo view {repo}: {e}" + ("  (is gh signed in? `gh auth login` in the operator's own terminal)" if "auth" in e.lower() else ""))
        L.run(["gh", "auth", "setup-git", "--hostname", "github.com"])
        if not origin:
            git("remote", "add", "origin", url)
    elif remote:
        if norm(remote) in upstreams:
            L.stop("that is the repository a module was imported from")
        if origin and origin != remote:
            L.stop(f"the origin is already {origin}")
        if not origin:
            git("remote", "add", "origin", remote)
    elif not origin:
        L.stop("no origin yet: publish.py --repo OWNER/NAME")
    c, o, e = git("push", "-u", "origin", "main", check=False)
    if c != 0:
        L.stop(f"git push: {e[-600:]}")
    say("ok", f"pushed to {git('remote', 'get-url', 'origin')} (branch main, {git('rev-parse', '--short', 'HEAD')})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
