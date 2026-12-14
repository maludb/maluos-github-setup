#!/bin/bash
# maluos-github-setup on this host, without a MaluOS server and without GitHub. In a scratch directory:
#   up/        three "upstream" repositories (hr, helpdesk, doccloud), stand-ins for github.com/maludb/maludb-os-*
#   apps/      what /srv/apps would be: clones of two of them, with this server's changes, a config/.env, a storage/
#   www/       what /var/www would be: a kernel with a config/.env, a vendor/ and an installer stub
#   remote.git the organization's repository, a bare repository in place of GitHub
#   apps2/, www2/  a second "server", rebuilt from remote.git
# Proves: the plan changes nothing; the import keeps upstream and local changes apart; nothing of the running tree
# is modified; secrets stay out and are refused by name and by content without their value being printed; the
# kernel is copied without its secrets; a module added later joins; an unadopted or re-cloned module cannot slip
# in; the restore rebuilds a server and keeps what it must.
#
#   tests/local-test.sh          (KEEP=1 keeps the scratch directory)
# Needs git, rsync, python3 and php. Touches nothing outside its scratch directory; never calls sudo or gh.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); S=$ROOT/scripts
W=$(mktemp -d "${TMPDIR:-/var/tmp}/maluos-ghs-test.XXXXXX")
trap '[ "${KEEP:-}" = 1 ] && echo "kept: $W" || rm -rf "$W"' EXIT
for t in git rsync python3 php; do command -v $t >/dev/null || { echo "needs $t"; exit 2; }; done
export MALUOS_GHS_TEST=1 MALUOS_APPS_DIR=$W/apps MALUOS_KERNEL_DIR=$W/www MALUOS_FIRSTBOOT_DONE=$W/done MALUOS_GHS_BACKUP=$W/backup
export GIT_CONFIG_GLOBAL=$W/gitconfig GIT_CONFIG_NOSYSTEM=1 PATH=$W/nobin:$PATH
mkdir -p "$W/nobin"; printf '#!/bin/sh\nexit 1\n' > "$W/nobin/gh"; chmod +x "$W/nobin/gh"     # no GitHub in the test
git config --global user.name Test; git config --global user.email test@example.com; git config --global init.defaultBranch main
git config --global protocol.file.allow always
fail=0; n=0
ok()   { n=$((n+1)); echo "  ok   $*"; }
bad()  { n=$((n+1)); fail=$((fail+1)); echo "  FAIL $*"; }
check(){ if (set +o pipefail; eval "$2") >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }
A=$W/apps; G() { git -C "$A" "$@"; }
TOKEN="ghp_$(printf 'a1B2%.0s' 1 2 3 4 5 6 7 8 9)"          # the shape of a GitHub token, made here so none is in this file

upstream() {  # key name
  mkdir -p "$W/up/$1"; ( cd "$W/up/$1"; git init -q
    mkdir -p app config db; echo "<?php // $2" > app/index.php; echo "create table t();" > db/001.sql
    echo "DB_PASSWORD=change-me" > config/.env.example
    printf 'config/.env\nstorage/\nlogs/\nvendor/\n' > .gitignore
    printf '{"schema":"maludb-os.application/1","catalog_key":"%s","name":"%s","version":"0.1.0","sso":{"path":"/sso"}}\n' "$1" "$2" > maludb-os.json
    git add -A; git commit -qm "$2 0.1.0"; git tag v0.1.0 )
}
install_app() { git clone -q "$W/up/$1" "$A/$1"; mkdir -p "$A/$1/storage" "$A/$1/vendor"
  echo "DB_PASSWORD=real-secret-$1" > "$A/$1/config/.env"; echo upload > "$A/$1/storage/file.bin"; echo lib > "$A/$1/vendor/lib.php"; }

echo "== a server: two applications from upstream, changed here; a kernel"
mkdir -p "$A"; for k in hr helpdesk doccloud; do upstream $k "App $k"; done
install_app hr; install_app helpdesk
echo "<?php // the organization's change" >> "$A/helpdesk/app/index.php"; echo "<?php // new page" > "$A/helpdesk/app/custom.php"; rm "$A/helpdesk/db/001.sql"
mkdir -p "$A/notes"; echo "not an application" > "$A/notes/readme.txt"
mkdir -p "$W/www/bin" "$W/www/config" "$W/www/vendor" "$W/www/app" "$W/www/mcp/registries" "$W/www/landing"
cat > "$W/www/bin/app_install.php" <<'PHP'
<?php // the installer's stand-in: records what it was asked, and writes the config/.env a real install would
$a = $argv; file_put_contents(getenv('MALUOS_KERNEL_DIR') . '/installer.log', implode(' ', array_slice($a, 1)) . "\n", FILE_APPEND);
if (!is_file($a[2] . '/maludb-os.json')) { fwrite(STDERR, "no manifest\n"); exit(1); }
if (!is_file($a[2] . '/config/.env')) { file_put_contents($a[2] . '/config/.env', "DB_PASSWORD=made-by-installer\n"); }
PHP
echo "KERNEL_SECRET=kernel-real-secret" > "$W/www/config/.env"; echo lib > "$W/www/vendor/x.php"; echo "<?php // kernel" > "$W/www/app/kernel.php"
echo '{"port":8841}' > "$W/www/mcp/registries/hr.json"; echo "<h1>our page</h1>" > "$W/www/landing/index.html"
echo '{"components":{"maludb-os-core":{"domain":"example.test","scheme":"https","admin_email":"admin@example.test","proxy_address":"192.0.2.1"}}}' > "$W/done"
before=$(cd "$A" && find hr helpdesk -path '*/.git' -prune -o -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum)

echo "== preflight and the plan change nothing"
out=$($S/preflight.py --human 2>&1)
check "preflight: no repository yet, both modules seen, notes is not a module" 'echo "$out" | grep -q "repo:    none yet" && echo "$out" | grep -q "helpdesk .*NOT in the repository" && echo "$out" | grep -q "notes .*not a MaluOS module"'
check "preflight: gh not signed in is the phase" 'echo "$out" | grep -q "phase:   gh-not-signed-in"'
out=$($S/adopt.py --plan 2>&1)
check "plan: lists both modules with their upstream and the kernel" 'echo "$out" | grep -q "adopt  helpdesk .*up/helpdesk at .*3 local" && echo "$out" | grep -q "kernel .*www"'
check "plan: created nothing" '[ ! -e "$A/.git" ] && [ -d "$A/hr/.git" ] && [ ! -e "$A/kernel" ]'

echo "== adopt: the repository, the import, this server's changes, the kernel"
out=$($S/adopt.py 2>&1); rc=$?
check "adopt: exit 0" '[ $rc = 0 ]'
[ $rc = 0 ] || echo "$out"
check "the running tree is byte for byte what it was" '[ "$(cd "$A" && find hr helpdesk -path "*/.git" -prune -o -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum)" = "$before" ]'
check "the modules own .git are set aside, not deleted" '[ ! -e "$A/hr/.git" ] && [ -d "$A/.upstream-git/hr.git" ] && [ -d "$A/.upstream-git/helpdesk.git" ]'
up_tree=$(git -C "$W/up/helpdesk" rev-parse 'HEAD^{tree}')
imp=$(G log --format=%H --grep='^Import helpdesk' | head -1)
check "import commit: helpdesk/ is exactly the upstream tree" '[ "$(G rev-parse "$imp:helpdesk")" = "$up_tree" ]'
check "then one commit with this server's 3 changes (changed, added, deleted)" '[ "$(G show --format= --name-status "$(G log --format=%H --grep="^helpdesk: this server" | head -1)" | sort | tr "\n\t" " :")" = "A:helpdesk/app/custom.php D:helpdesk/db/001.sql M:helpdesk/app/index.php " ]'
check "hr had no changes: no second commit for it" '[ -z "$(G log --format=%H --grep="^hr: this server")" ]'
check "manifest: upstream url and commit of each module" 'python3 -c "import json,sys; m=json.load(open(\"$A/maluos-modules.json\")); h=m[\"modules\"][\"helpdesk\"]; assert h[\"upstream\"][\"commit\"]==\"$(git -C "$W/up/helpdesk" rev-parse HEAD)\" and h[\"upstream\"][\"url\"].endswith(\"up/helpdesk\") and h[\"local_changes\"]==3 and not h.get(\"pending\") and m[\"kernel\"]"'
check "no secret, storage or vendor file is tracked" '! G ls-files | grep -E "(^|/)\.env$|storage/|vendor/|registries/hr.json"'
check "no secret value anywhere in the history" '! G grep -q -e real-secret -e kernel-real-secret $(G rev-list --all)'
check "kernel: code and landing page copied, tracked; secrets and registries not copied at all" 'G ls-files --error-unmatch kernel/app/kernel.php kernel/landing/index.html kernel/bin/app_install.php && [ ! -e "$A/kernel/config/.env" ] && [ ! -e "$A/kernel/vendor" ] && [ ! -e "$A/kernel/mcp/registries/hr.json" ]'
check "notes (no maludb-os.json) is left out and ignored" '! G ls-files | grep -q "^notes/" && [ -z "$(G status --porcelain)" ]'
check "CLAUDE.md and README.md at the root" 'grep -q "organization.s own repository" "$A/CLAUDE.md" && grep -q "helpdesk/" "$A/README.md"'
check "adopt again: nothing to do, no new commit" 'h=$(G rev-parse HEAD); $S/adopt.py | grep -q "nothing new to commit" && [ "$(G rev-parse HEAD)" = "$h" ]'

echo "== publish and save"
git init -q --bare "$W/remote.git"; git -C "$W/remote.git" symbolic-ref HEAD refs/heads/main
check "publish: refuses a module's upstream as the organization's repository" '! $S/publish.py --remote "$W/up/hr"'
check "publish --remote: pushed" '$S/publish.py --remote "$W/remote.git" && [ "$(git -C "$W/remote.git" rev-parse main)" = "$(G rev-parse HEAD)" ]'
echo "<?php // integration between hr and helpdesk" > "$A/hr/app/bridge.php"; echo "<?php // kernel change" >> "$W/www/app/kernel.php"
out=$($S/save.py -m "Bridge hr and helpdesk" 2>&1)
check "save: commits the module change and the kernel change, pushes" 'G show --format= --name-only HEAD | grep -q "^hr/app/bridge.php" && G show --format= --name-only HEAD | grep -q "^kernel/app/kernel.php" && [ "$(git -C "$W/remote.git" rev-parse main)" = "$(G rev-parse HEAD)" ]'
check "save again: nothing changed" '$S/save.py | grep -q "nothing changed"'
echo "API=$TOKEN" > "$A/hr/app/settings.php"
out=$($S/save.py 2>&1); rc=$?
check "save: refuses a file holding a token, names the file, exit 3" '[ $rc = 3 ] && echo "$out" | grep -q "hr/app/settings.php"'
check "…without printing the token, and without committing or staging it" '! echo "$out" | grep -q "$TOKEN" && ! G grep -q "$TOKEN" HEAD && [ -z "$(G diff --cached --name-only)" ]'
rm "$A/hr/app/settings.php"; mkdir -p "$A/hr/deploy"; echo "X=1" > "$A/hr/deploy/prod.env"; cp "$A/hr/deploy/prod.env" "$A/hr/deploy/.env.production"
out=$($S/save.py 2>&1); rc=$?
check "save: refuses a file with a secret's name (prod.env); .env.production is ignored outright" '[ $rc = 3 ] && echo "$out" | grep -q "hr/deploy/prod.env" && ! echo "$out" | grep -q ".env.production"'
echo "hr/deploy/prod.env" > "$A/.maluos-secrets-allow"
check "save: the allow list lets a named file through" '$S/save.py -m "prod.env is a sample" && G ls-files --error-unmatch hr/deploy/prod.env'

echo "== a module installed later"
install_app doccloud; echo "<?php // changed" >> "$A/doccloud/app/index.php"
check "save: does not take the new module, says so" 'out=$($S/save.py 2>&1); echo "$out" | grep -q "doccloud is installed but not in the repository" && ! G ls-files | grep -q "^doccloud/"'
check "verify: warns about it" '$S/verify.py --local | grep -q "WARN  doccloud: installed, NOT in the repository"'
check "preflight: phase modules-to-add" '$S/preflight.py | grep -q "phase:   modules-to-add"'
check "adopt doccloud: imported, with its 1 local change" '$S/adopt.py doccloud | grep -q "doccloud: in the repository, imported from .* 1 file" && [ "$(G rev-parse "$(G log --format=%H --grep="^Import doccloud" | head -1):doccloud")" = "$(git -C "$W/up/doccloud" rev-parse "HEAD^{tree}")" ]'
check "the earlier modules are untouched by that import" '[ "$(G rev-parse HEAD:hr/app/bridge.php)" = "$(git hash-object "$A/hr/app/bridge.php")" ]'
check "save pushes it; verify passes" '$S/save.py && $S/verify.py --local && [ "$(git -C "$W/remote.git" rev-parse main)" = "$(G rev-parse HEAD)" ]'
check "adopt --include takes a directory without a manifest" '$S/adopt.py --include notes && G ls-files --error-unmatch notes/readme.txt'
git clone -q "$W/up/hr" "$W/again"; mv "$W/again/.git" "$A/hr/.git"
check "a module cloned again over the organization's copy: save refuses, verify fails" '! $S/save.py && ! $S/verify.py --local'
rm -rf "$A/hr/.git"; $S/save.py >/dev/null 2>&1

echo "== rebuild a second server from the repository"
export MALUOS_APPS_DIR=$W/apps2 MALUOS_KERNEL_DIR=$W/www2; A2=$W/apps2
mkdir -p "$A2" "$W/www2/bin" "$W/www2/app" "$W/www2/config"; cp "$W/www/bin/app_install.php" "$W/www2/bin/"
echo "<?php // kernel as packaged" > "$W/www2/app/kernel.php"; echo "KERNEL_SECRET=second-server" > "$W/www2/config/.env"
git clone -q "$W/up/hr" "$A2/hr"; echo "DB_PASSWORD=second-hr" > "$A2/hr/config/.env"; mkdir -p "$A2/hr/storage"; echo data > "$A2/hr/storage/keep.bin"   # first boot's default application
out=$($S/restore.py --remote "$W/remote.git" --plan 2>&1)
check "restore --plan: says what it would do, touches no module" 'echo "$out" | grep -q "module hr .*installed here" && echo "$out" | grep -q "module doccloud .*not here yet" && [ -d "$A2/hr/.git" ] && [ ! -e "$A2/doccloud" ]'
out=$($S/restore.py --remote "$W/remote.git" 2>&1); rc=$?
check "restore: exit 0" '[ $rc = 0 ]'; [ $rc = 0 ] || echo "$out"
check "the organization's code is in place for every module" '[ -f "$A2/hr/app/bridge.php" ] && [ -f "$A2/helpdesk/app/custom.php" ] && [ ! -e "$A2/helpdesk/db/001.sql" ] && grep -q changed "$A2/doccloud/app/index.php"'
check "what first boot gave the existing module is kept: config/.env, storage/" 'grep -q second-hr "$A2/hr/config/.env" && [ -f "$A2/hr/storage/keep.bin" ] && [ -d "$A2/.upstream-git/hr.git.before-restore" ]'
check "the kernel: the organization's code over the package's, a backup taken, config/.env untouched" 'grep -q "kernel change" "$W/www2/app/kernel.php" && [ -f "$W/www2/landing/index.html" ] && grep -q second-server "$W/www2/config/.env" && grep -rq "as packaged" "$W/backup"/kernel-*/app/kernel.php'
check "the installer ran for each module, hr first, with the office's own values" '[ "$(sed -n 1p "$W/www2/installer.log")" = "apply $A2/hr --by admin@example.test --domain example.test --scheme https --grant-standing-departments --hire-agents --proxy-address 192.0.2.1" ] && [ "$(grep -c "^apply" "$W/www2/installer.log")" = 3 ]'
check "the new server is a working copy: clean, same commit, verify passes" '[ "$(git -C "$A2" rev-parse HEAD)" = "$(G rev-parse HEAD)" ] && [ -z "$(git -C "$A2" status --porcelain)" ] && $S/verify.py --local'
check "restore again: refused, the server is set up" '! $S/restore.py --remote "$W/remote.git"'
echo "<?php // from server two" > "$A2/helpdesk/app/two.php"
check "the new server saves like the first" '$S/save.py -m "From the new server" && [ "$(git -C "$W/remote.git" rev-parse main)" = "$(git -C "$A2" rev-parse HEAD)" ]'

echo; echo "$n checks, $fail failed"; [ $fail = 0 ]
