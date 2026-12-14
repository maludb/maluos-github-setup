#!/bin/bash
# restore-apply.sh (root): the two privileged steps of restore.py.
#
#   restore-apply.sh kernel [--force]   copy /srv/apps/kernel over /var/www. First a copy of what is there goes to
#                                       /var/backups/maluos-github-setup/kernel-<time>/. Refused when the kernel
#                                       package's version is not the one the repository records, unless --force.
#                                       Nothing is deleted from /var/www; config/.env is never touched.
#   restore-apply.sh app KEY            run the kernel's installer for /srv/apps/KEY with this office's own domain,
#                                       scheme and administrator (from first boot's state), as first boot does.
set -euo pipefail
APPS=/srv/apps; WWW=/var/www; PKG=maludb-os-core; DONE=/var/lib/maluos/firstboot/done; BK=/var/backups/maluos-github-setup
if [ "$(id -u)" -ne 0 ]; then
  [ "${MALUOS_GHS_TEST:-}" = 1 ] || { echo "restore-apply.sh runs as root (sudo)" >&2; exit 1; }
  APPS=${MALUOS_APPS_DIR:-$APPS}; WWW=${MALUOS_KERNEL_DIR:-$WWW}; DONE=${MALUOS_FIRSTBOOT_DONE:-$DONE}; BK=${MALUOS_GHS_BACKUP:-$BK}; U=$(id -un)
else
  U=${SUDO_USER:-}
  [ -n "$U" ] && [ "$U" != root ] && id "$U" >/dev/null 2>&1 || { echo "restore-apply.sh: call it with sudo from the operator's account" >&2; exit 1; }
fi
[ -f "$WWW/bin/app_install.php" ] || { echo "no kernel at $WWW: install the kernel first" >&2; exit 1; }
[ -f "$APPS/maluos-modules.json" ] || { echo "$APPS is not a working copy of the organization's repository" >&2; exit 1; }

case "${1:-}" in
kernel)
  [ -d "$APPS/kernel" ] && [ ! -L "$APPS/kernel" ] || { echo "the repository has no kernel/" >&2; exit 1; }
  want=$(python3 -c 'import json,sys; print((json.load(open(sys.argv[1])).get("kernel") or {}).get("package_version") or "")' "$APPS/maluos-modules.json")
  have=$(dpkg-query -W -f='${Version}' "$PKG" 2>/dev/null || true)
  if [ "$want" != "$have" ] && [ "${2:-}" != --force ]; then
    echo "the kernel package here is '${have:-unknown}', the repository's kernel/ was copied from '${want:-unknown}'" >&2; exit 4
  fi
  ts=$(date -u +%Y%m%dT%H%M%SZ); mkdir -p "$BK"; chmod 700 "$BK"
  rsync -rlpt --exclude=/vendor/ --exclude=/mcp/venv/ --exclude=/web/node_modules/ --exclude=/web/.next/ --exclude=/storage/ \
        --exclude=/config/.env --exclude='*.log' "$WWW/" "$BK/kernel-$ts/"
  n=$(rsync -rl --checksum --itemize-changes --exclude=/.gitignore --exclude=/.maluos-package-changes.txt --exclude=/config/.env \
        "$APPS/kernel/" "$WWW/" | grep -c '^>f' || true)
  echo "ok    kernel: $n file(s) of the organization's put over $WWW (what was there: $BK/kernel-$ts)"
  echo "      NOTE new kernel migrations (db/) and a changed front end (web/) are the kernel's own steps: sudo maluctl provision --force"
  ;;
app)
  key=${2:-}
  [[ "$key" =~ ^[a-z][a-z0-9_]{1,31}$ ]] || { echo "not an application key: '$key'" >&2; exit 2; }
  [ -f "$APPS/$key/maludb-os.json" ] || { echo "$APPS/$key holds no maludb-os.json" >&2; exit 1; }
  [ -f "$DONE" ] || { echo "first boot's state ($DONE) is missing: the kernel is not provisioned on this server yet" >&2; exit 1; }
  mapfile -t v < <(python3 - "$DONE" <<'PY'
import json, sys
c = (json.load(open(sys.argv[1])).get("components") or {}).get("maludb-os-core") or {}
for k in ("admin_email", "domain", "scheme", "proxy_address"):
    print(c.get(k) or "")
PY
)
  by=${v[0]}; domain=${v[1]}; scheme=${v[2]:-http}; proxy=${v[3]:-}
  [ -n "$by" ] && [ -n "$domain" ] || { echo "first boot's state names no domain or administrator for the kernel" >&2; exit 1; }
  if [ "$(id -u)" -eq 0 ]; then
    # the state the installer leaves after its own clone: the operator's, group www-data, config/ closed to others
    G=www-data
    find "$APPS/$key" \( -path "$APPS/$key/storage" -o -path "$APPS/$key/logs" \) -prune -o -print0 | xargs -0 -r chown -h "$U:$G"
    [ -d "$APPS/$key/config" ] && chmod 750 "$APPS/$key/config"
  fi
  cmd=(php bin/app_install.php apply "$APPS/$key" --by "$by" --domain "$domain" --scheme "$scheme" --grant-standing-departments --hire-agents)
  [ -n "$proxy" ] && [ "$scheme" = https ] && cmd+=(--proxy-address "$proxy")
  cd "$WWW"
  HOME=/root COMPOSER_ALLOW_SUPERUSER=1 COMPOSER_NO_INTERACTION=1 GIT_TERMINAL_PROMPT=0 "${cmd[@]}"
  ;;
*)
  echo "restore-apply.sh kernel [--force] | app KEY" >&2; exit 2;;
esac
