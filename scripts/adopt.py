#!/usr/bin/env python3
"""adopt.py: make /srv/apps the organization's repository, and bring modules into it.

  adopt.py --plan                  say what would be done; change nothing
  adopt.py                         every installed module that is not in the repository yet, and the kernel
  adopt.py KEY [KEY…]              only these directories of /srv/apps
  adopt.py --include DIR           also a directory without a maludb-os.json (the organization's own application)
  adopt.py --no-kernel             leave /var/www out

The first run creates the repository; a later run adds what was installed since. Safe to repeat.

For a module that is a clone of an upstream repository, two commits are made: the upstream's files exactly
as they were at the commit that was installed, then this server's changes on top of them. The module's own
.git is moved to /srv/apps/.upstream-git/<key>.git (kept, ignored), so the module is no longer tied to its
upstream. Files in the running system are never touched.
"""
import os, sys, tempfile
import ghs_lib as L
from ghs_lib import git, say


def baseline(key, info):
    """The upstream's tree at the installed commit, as a commit of ours under <key>/, without touching a
    file of the working tree: the objects are copied from the module's own repository."""
    d = os.path.join(L.APPS, key)
    mg = lambda *a, **k: git("-c", f"safe.directory={d}", "-C", d, *a, **k)
    tree = mg("rev-parse", "HEAD^{tree}")
    objs = "\n".join(line.split(" ", 1)[0] for line in mg("rev-list", "--objects", tree).splitlines()) + "\n"
    import subprocess
    pack = subprocess.run(["git", "-c", f"safe.directory={d}", "-C", d, "pack-objects", "--stdout", "-q"],
                          input=objs.encode(), capture_output=True)
    if pack.returncode != 0:
        L.stop(f"{key}: could not read its repository: {pack.stderr.decode(errors='replace')[-300:]}")
    un = subprocess.run(["git", "unpack-objects", "-q"], cwd=L.APPS, input=pack.stdout, capture_output=True)
    if un.returncode != 0:
        L.stop(f"{key}: could not copy its files into the repository: {un.stderr.decode(errors='replace')[-300:]}")
    have_head = git("rev-parse", "-q", "--verify", "HEAD", check=False)[0] == 0
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": os.path.join(tmp, "index")}
        if have_head:
            git("read-tree", "HEAD", env=env)
            git("rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", key, env=env)
        git("read-tree", f"--prefix={key}/", tree, env=env)
        newtree = git("write-tree", env=env)
    src = info.get("origin") or "a local repository"
    msg = f"Import {key} from {src}\n\nUpstream commit {info['commit']} ({info.get('ref') or 'no tag'}), unchanged."
    args = ["commit-tree", newtree, "-m", msg] + (["-p", git("rev-parse", "HEAD")] if have_head else [])
    new = git(*args)
    git("update-ref", "HEAD", new)
    git("reset", "-q")


def set_aside(key):
    """The module's own .git leaves the working tree; nothing of it is deleted."""
    dst_dir = os.path.join(L.APPS, L.BACKUP)
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, key + ".git")
    n = 1
    while os.path.exists(dst):
        n += 1
        dst = os.path.join(dst_dir, f"{key}.git.{n}")
    os.rename(os.path.join(L.APPS, key, ".git"), dst)
    return dst


def local_changes(key, entry):
    """This server's own state of the module, on top of the import."""
    git("reset", "-q", check=False)
    git("add", "-A", "--", key)
    bad = L.staged_problems()
    if bad:
        L.refuse_staged(bad, key)
    n = len([x for x in git("diff", "--cached", "--name-only", "-z").split("\0") if x])
    has_up = bool((entry.get("upstream") or {}).get("commit"))
    made = L.commit(f"{key}: this server's changes at import ({n} files)" if has_up else f"Add {key} ({n} files)")
    entry["local_changes"] = n if has_up else None
    entry.pop("pending", None)
    return n if made else 0


def adopt(key, info, m):
    entry = m["modules"].get(key)
    if entry is None:
        if key == L.KDIR or not L.KEY_RE.match(key):
            L.stop(f"{key!r} cannot be a module directory in the repository")
        entry = {"name": info.get("name"), "catalog_key": info.get("catalog_key"), "version": info.get("version"),
                 "upstream": None, "adopted": L.now(), "pending": True}
        if info["nested_git"] and info.get("commit"):
            entry["upstream"] = {"url": info.get("origin"), "commit": info["commit"], "ref": info.get("ref")}
        m["modules"][key] = entry
        L.write_gitignore(m)
        if entry["upstream"]:
            baseline(key, info)
        if info["nested_git"]:
            entry["upstream_git"] = os.path.relpath(set_aside(key), L.APPS)
        L.save_manifest(m)
    n = local_changes(key, entry)
    L.save_manifest(m)
    up = entry.get("upstream")
    say("ok", f"{key}: in the repository" + (f", imported from {up['url']} at {up['commit'][:12]}" if up else ", no upstream record")
        + (f", {n} file(s) of this server's own on top" if up and n else ""))


def sync_kernel(m):
    c, o, e = L.root_script("kernel-sync.sh")
    if c != 0:
        L.stop(f"kernel-sync.sh: {e or o}")
    prev = m.get("kernel") or {}
    m["kernel"] = {"source": L.KERNEL, "package": L.KERNEL_PACKAGE, "package_version": L.kernel_version(),
                   "added": prev.get("added") or L.now(), "synced": prev.get("synced") or L.now()}
    L.write_gitignore(m)
    if prev and git("status", "--porcelain", "--", L.KDIR):
        m["kernel"]["synced"] = L.now()
    L.write_gitignore(m)


def main(argv):
    L.not_root()
    plan = "--plan" in argv
    no_kernel = "--no-kernel" in argv
    include, keys, a = [], [], [x for x in argv if x not in ("--plan", "--no-kernel")]
    while a:
        x = a.pop(0)
        if x == "--include":
            if not a:
                L.stop("--include needs a directory name")
            include.append(a.pop(0).strip("/"))
        elif x.startswith("-"):
            print(__doc__); return 2
        else:
            keys.append(x.strip("/"))
    if not os.path.isdir(L.APPS):
        L.stop(f"{L.APPS} does not exist: no MaluOS application is installed on this machine")
    mods, others = L.scan_disk()
    by_dir = {i["dir"]: i for i in mods + others}
    for k in keys + include:
        if k not in by_dir:
            L.stop(f"{L.APPS}/{k} is not a directory")
    for k in keys:
        if not by_dir[k]["is_module"]:
            L.stop(f"{k} has no maludb-os.json; if it is the organization's own application, say --include {k}")
    m = L.load_manifest()
    wanted = keys + include if (keys or include) else [i["dir"] for i in mods]
    todo = [k for k in wanted if k not in m["modules"] or m["modules"][k].get("pending") or by_dir[k]["nested_git"]]
    known_nested = [k for k in todo if k in m["modules"] and not m["modules"][k].get("pending") and by_dir[k]["nested_git"]]
    if known_nested:
        L.stop(f"{', '.join(known_nested)}: already in the repository, yet the directory has a .git of its own again "
               f"(was it cloned again?). Compare it with `git -C {L.APPS} status`, then remove that .git or the directory.")
    do_kernel = not no_kernel and L.kernel_present() and (not (keys or include) or not m.get("kernel"))
    skipped = [i["dir"] for i in others if i["dir"] not in include and i["dir"] not in m["modules"]]

    if plan:
        print(f"repository: {L.APPS} " + ("(exists)" if L.has_repo() else "(would be created, branch main)"))
        for k in todo:
            i = by_dir[k]
            src = f"{i.get('origin') or 'local'} at {(i.get('commit') or '')[:12]}, {i.get('changed', 0)} local change(s)" if i["nested_git"] else "no upstream record"
            print(f"  adopt  {k:<28} {src}")
        for k in sorted(m["modules"]):
            if k not in todo:
                print(f"  have   {k}")
        if do_kernel:
            print(f"  kernel {L.KERNEL} -> {L.KDIR}/ ({L.KERNEL_PACKAGE} {L.kernel_version() or 'version unknown'})")
        for k in skipped:
            print(f"  skip   {k:<28} no maludb-os.json (--include {k} to take it)")
        return 0

    notmine = [k for k in todo if not by_dir[k]["mine"]]
    if notmine or os.stat(L.APPS).st_uid != os.geteuid():
        c, o, e = L.root_script("own.sh")
        if c != 0:
            L.stop(f"own.sh: {e or o}")
        say("ok", "ownership: " + (o.splitlines()[-1] if o else "done"))
    if not L.has_repo():
        git("init", "-q", "-b", "main")
        say("ok", f"repository created at {L.APPS} (branch main)")
    L.ensure_identity()
    L.write_gitignore(m)
    for k in todo:
        adopt(k, by_dir[k], m)
    if do_kernel:
        sync_kernel(m)
    L.save_manifest(m)
    L.write_claude_md()
    L.write_readme(m)
    git("reset", "-q", check=False)
    git("add", "-A")
    bad = L.staged_problems()
    if bad:
        L.refuse_staged(bad, "the kernel and the repository's own files")
    names = ", ".join(todo) if todo else "no new module"
    made = L.commit(f"maluos-github-setup: {names}" + ("; kernel" if do_kernel else ""))
    if do_kernel:
        say("ok", f"kernel: {L.KERNEL} copied to {L.KDIR}/ ({L.KERNEL_PACKAGE} {m['kernel']['package_version'] or 'version unknown'})")
    elif not no_kernel and not (keys or include) and not L.kernel_present():
        say("WARN", f"no kernel at {L.KERNEL}: only the modules are in the repository")
    for k in skipped:
        say("note", f"{k}: left out, it has no maludb-os.json (adopt.py --include {k} takes it)")
    say("ok", f"{len(m['modules'])} module(s) in the repository" + (", committed" if made else ", nothing new to commit"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
