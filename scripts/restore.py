#!/usr/bin/env python3
"""restore.py: rebuild a server from the organization's repository. Run on the NEW server, after the MaluOS
ISO, first boot and the kernel (see RESTORE.md).

  restore.py --repo OWNER/NAME --plan     say what would be done; change nothing but a fetch into /srv/apps/.git
  restore.py --repo OWNER/NAME            do it
  restore.py --remote URL …               another git host
  options: --force-kernel   put kernel/ over /var/www although the kernel package's version differs
           --no-kernel      leave /var/www as the package installed it
           --no-install     put the code in place only; do not run the kernel's installer for the modules

What it does: /srv/apps becomes a working copy of the repository (a module that first boot installed from
upstream keeps its config/.env, vendor/ and storage/, its code becomes the organization's, and its own .git
is set aside); kernel/ is copied over /var/www after a backup; then the kernel's own installer
(bin/app_install.php apply) runs for every module, which creates what is missing: database, roles,
migrations, config/.env, the vhost, the units, the registration. No data is restored: databases and
storage/ come from the organization's backups.
"""
import json, os, sys
import ghs_lib as L
from ghs_lib import git, say


def main(argv):
    L.not_root()
    repo = remote = None; plan = False; force_kernel = False; kernel = True; install = True
    a = list(argv)
    while a:
        x = a.pop(0)
        if x == "--repo" and a: repo = a.pop(0)
        elif x == "--remote" and a: remote = a.pop(0)
        elif x == "--plan": plan = True
        elif x == "--force-kernel": force_kernel = True
        elif x == "--no-kernel": kernel = False
        elif x == "--no-install": install = False
        else:
            print(__doc__); return 2
    url = remote or (f"https://github.com/{repo}.git" if repo else None)
    if not os.path.isdir(L.APPS):
        L.stop(f"{L.APPS} does not exist: the kernel (package {L.KERNEL_PACKAGE}) is not installed on this server yet")
    if os.stat(L.APPS).st_uid != os.geteuid():
        if plan:
            L.stop(f"{L.APPS} is not this account's yet; run without --plan after the bootstrap, or `sudo own.sh` first")
        c, o, e = L.root_script("own.sh")
        if c != 0:
            L.stop(f"own.sh: {e or o}")
    if L.has_repo():
        origin = git("remote", "get-url", "origin", check=False)[1]
        if git("rev-parse", "-q", "--verify", "HEAD", check=False)[0] == 0:
            L.stop(f"{L.APPS} is already a repository with commits (origin {origin or 'none'}): this server is set up; "
                   f"use save.py and adopt.py here, not restore.py")
        if url and origin and origin != url:
            L.stop(f"an earlier restore pointed at {origin}; remove {L.APPS}/.git to start again with {url}")
        url = url or origin
    if not url:
        L.stop("which repository? --repo OWNER/NAME")
    if not L.has_repo():
        git("init", "-q", "-b", "main")
        git("remote", "add", "origin", url)
    if "github.com" in url:
        L.run(["gh", "auth", "setup-git", "--hostname", "github.com"])
    c, o, e = git("fetch", "-q", "origin", "main", check=False)
    if c != 0:
        L.stop(f"could not fetch {url}: {e[-400:]}" + ("  (private repository: `gh auth login` in the operator's own terminal first)" if "github.com" in url else ""))
    c, o, e = git("show", f"FETCH_HEAD:{L.MANIFEST}", check=False)
    if c != 0:
        L.stop(f"{url} has no {L.MANIFEST}: it was not made by maluos-github-setup")
    m = json.loads(o)
    keys = sorted(m["modules"], key=lambda k: (k != "hr", list(m["modules"]).index(k)))
    mods, others = L.scan_disk()
    here = {i["dir"]: i for i in mods + others}
    want_kernel = kernel and bool(m.get("kernel")) and L.kernel_present()
    have_v, repo_v = L.kernel_version(), (m.get("kernel") or {}).get("package_version")

    print(f"from:    {url} at {git('rev-parse', '--short', 'FETCH_HEAD')}")
    for k in keys:
        print(f"  module {k:<26} " + ("installed here: its code becomes the organization's, the rest stays" if k in here else "not here yet: installed from the repository"))
    for k in sorted(set(here) - set(keys)):
        print(f"  extra  {k:<26} on this server, not in the repository: left alone")
    if m.get("kernel"):
        print(f"  kernel {L.KERNEL}: package here {have_v or 'unknown'}, repository made with {repo_v or 'unknown'}"
              + ("" if kernel else "  (--no-kernel: left alone)"))
    if want_kernel and have_v != repo_v and not force_kernel:
        say("STOP", f"the kernel package here is {have_v}, the repository's kernel/ was copied from {repo_v}",
            f"install {L.KERNEL_PACKAGE} {repo_v} first, or accept the difference with --force-kernel, or keep the package's kernel with --no-kernel")
        return 4
    if plan:
        return 0

    for k in keys:
        if k in here and here[k]["nested_git"]:
            dst_dir = os.path.join(L.APPS, L.BACKUP); os.makedirs(dst_dir, exist_ok=True)
            dst = os.path.join(dst_dir, f"{k}.git.before-restore"); n = 1
            while os.path.exists(dst):
                n += 1; dst = os.path.join(dst_dir, f"{k}.git.before-restore.{n}")
            os.rename(os.path.join(L.APPS, k, ".git"), dst)
    git("checkout", "-q", "-f", "-B", "main", "FETCH_HEAD")
    git("branch", "-q", "--set-upstream-to=origin/main", check=False)
    git("update-ref", "refs/remotes/origin/main", "FETCH_HEAD")
    say("ok", f"{L.APPS} is a working copy of {url}")
    stray = [l for l in git("status", "--porcelain").splitlines() if l.startswith("??")]
    if stray:
        say("note", f"{len(stray)} file(s) here are not in the repository (the upstream had them, the organization removed them, or they are new): left in place; `git -C {L.APPS} status` lists them")
    fail = 0
    if want_kernel:
        c, o, e = L.root_script("restore-apply.sh", "kernel", *(["--force"] if force_kernel else []))
        print(o) if o else None
        if c != 0:
            say("FAIL", f"kernel: {e[-400:]}"); return 1
    if install:
        for k in keys:
            if not os.path.isfile(os.path.join(L.APPS, k, "maludb-os.json")):
                say("note", f"{k}: no maludb-os.json, nothing to install (its code is in place)"); continue
            c, o, e = L.root_script("restore-apply.sh", "app", k)
            if c == 0:
                say("ok", f"{k}: installed by the kernel's installer")
            else:
                fail += 1
                say("FAIL", f"{k}: the installer stopped", (e or o)[-500:].replace("\n", " | "))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
