#!/bin/bash
# kernel-sync.sh (root): copy the kernel's code from /var/www to /srv/apps/kernel, where the repository tracks it.
# One direction only: /var/www is the kernel that runs, kernel/ is its copy, overwritten here. Left out: secrets
# (config/.env), what the package or a build produces (vendor/, the Python environment, the built front end),
# uploaded files, and the application registries written for this installation.
#
# Beside the copy: kernel/.gitignore (the same exclusions, a second guard) and kernel/.maluos-package-changes.txt,
# the files that differ from the installed package (dpkg --verify): the kernel changes this organization made.
#
# No arguments. Safe to repeat.
set -euo pipefail
SRC=/var/www; DST=/srv/apps/kernel; PKG=maludb-os-core
if [ "$(id -u)" -ne 0 ]; then
  [ "${MALUOS_GHS_TEST:-}" = 1 ] || { echo "kernel-sync.sh runs as root (sudo)" >&2; exit 1; }
  SRC=${MALUOS_KERNEL_DIR:-$SRC}; DST=${MALUOS_APPS_DIR:-/srv/apps}/kernel; U=$(id -un)
else
  U=${SUDO_USER:-}
  [ -n "$U" ] && [ "$U" != root ] && id "$U" >/dev/null 2>&1 || { echo "kernel-sync.sh: call it with sudo from the operator's account" >&2; exit 1; }
fi
[ -f "$SRC/bin/app_install.php" ] || { echo "kernel-sync.sh: no kernel at $SRC" >&2; exit 1; }
[ ! -L "$DST" ] || { echo "kernel-sync.sh: $DST is a link; refusing" >&2; exit 1; }
command -v rsync >/dev/null || { echo "kernel-sync.sh: rsync is not installed (bootstrap.sh installs it)" >&2; exit 1; }
EXCLUDES=(/config/.env '/config/.env.bak*' /.env '*.env.bak*' /.claude/ /.git/ /.gitignore /.maluos-package-changes.txt
          /vendor/ '*.log' /mcp/venv/ __pycache__/ '*.egg-info/' '*.pyc' /storage/ /logs/
          /web/node_modules/ /web/.next/ /web/out/ /web/.env.local claude-log/
          '/mcp/registries/*.json' '/mcp/registries/backup-*/')
args=(); for x in "${EXCLUDES[@]}"; do args+=(--exclude="$x"); done
mkdir -p "$DST"
rsync -rlpt --delete "${args[@]}" "$SRC/" "$DST/"
{
  echo "# written by maluos-github-setup at every save: what never leaves /var/www"
  for x in "${EXCLUDES[@]}"; do case "$x" in /.gitignore|/.maluos-package-changes.txt|/.git/) ;; *) echo "$x";; esac; done
} > "$DST/.gitignore"
if dpkg-query -W "$PKG" >/dev/null 2>&1; then
  { echo "# $PKG $(dpkg-query -W -f='${Version}' "$PKG"): files under $SRC that differ from the package (dpkg --verify)"
    dpkg --verify "$PKG" 2>/dev/null | awk -v s="$SRC/" 'index($NF, s) == 1 {print $NF}' | sort || true
  } > "$DST/.maluos-package-changes.txt"
fi
if [ "$(id -u)" -eq 0 ]; then chown -R -h "$U": "$DST"; fi
chmod -R u+rwX "$DST"
echo "kernel: $SRC copied to $DST"
