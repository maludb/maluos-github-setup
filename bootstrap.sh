#!/bin/bash
# bootstrap.sh: the operator's one privileged step, in their own terminal, as the operator (not root).
#
#   1. install the tools the setup needs when one is missing (git, rsync, gh: the GitHub command line);
#   2. install this tree root-owned under /usr/local/share/maluos/claude-plugins/maluos-github-setup;
#   3. show, then install, the sudoers rule that lets its three root scripts run without a password
#      (Claude Code's shell cannot answer sudo's prompt);
#   4. link the launcher as /usr/local/bin/maluos-github-setup.
#
#   From a clone:    ~/maluos-github-setup/bootstrap.sh
#   Without git:     curl -fsSL https://raw.githubusercontent.com/maludb/maluos-github-setup/main/bootstrap.sh | bash
#   Options:         --yes        do not ask before the sudoers rule
#                    --sudoers    (re)install only the sudoers rule
#                    --remove     take away the rule, the launcher and the installed tree; /srv/apps and the
#                                 repository in it are not touched
#
# The rule never names the clone in your home: a password-free rule on files a session can edit would be
# root for anything that can write there. Run this again after `git pull` to install a newer version.
set -euo pipefail
REPO=https://github.com/maludb/maluos-github-setup
NAME=maluos-github-setup
LOCAL_ROOT=/usr/local/share/maluos/claude-plugins/$NAME
SUDOERS=/etc/sudoers.d/$NAME
NEEDS="git rsync gh"
YES=0; ONLY_SUDOERS=0; REMOVE=0
for a in "$@"; do case "$a" in --yes) YES=1;; --sudoers) ONLY_SUDOERS=1;; --remove) REMOVE=1;; *) echo "unknown option $a" >&2; exit 2;; esac; done
[ "$(id -u)" -ne 0 ] || { echo "run bootstrap.sh as the operator account, not as root: it calls sudo itself" >&2; exit 1; }

if [ "$REMOVE" = 1 ]; then
  sudo rm -f "$SUDOERS" /usr/local/bin/$NAME
  sudo rm -rf "$LOCAL_ROOT"
  echo "removed: $SUDOERS, /usr/local/bin/$NAME, $LOCAL_ROOT  (/srv/apps and its repository are as they were)"
  exit 0
fi
[ -d /srv/apps ] || echo "warning: /srv/apps is missing; this does not look like a MaluOS server with applications. Continuing." >&2

install_sudoers() {
  local root="$1" tmp ans
  tmp=$(mktemp)
  sed "s|@PLUGIN_ROOT@|$root|g" "$root/sudoers/$NAME" > "$tmp"
  if [ "$YES" = 0 ]; then
    echo; echo "Three scripts need root (the ownership of /srv/apps, the kernel's copy, a restore). Claude Code's shell cannot"
    echo "answer a sudo password prompt, so this rule lets members of the sudo group run exactly these scripts without one:"
    echo; sed 's/^/    /' "$tmp"; echo
    read -r -p "Install $SUDOERS? [y/N] " ans < /dev/tty
    case "$ans" in y|Y|yes) ;; *) echo "skipped: the setup cannot run its root scripts until the rule exists (bootstrap.sh --sudoers)"; rm -f "$tmp"; return 0;; esac
  fi
  sudo visudo -cf "$tmp" >/dev/null
  sudo install -m 440 -o root -g root "$tmp" "$SUDOERS"; rm -f "$tmp"
  echo "sudoers rule installed for $root/scripts/{own.sh,kernel-sync.sh,restore-apply.sh}"
}

if [ "$ONLY_SUDOERS" = 1 ]; then
  [ -f "$LOCAL_ROOT/.claude-plugin/plugin.json" ] || { echo "nothing installed at $LOCAL_ROOT; run bootstrap.sh without --sudoers" >&2; exit 1; }
  install_sudoers "$LOCAL_ROOT"; exit 0
fi

# 1. the tools
missing=""
for p in $NEEDS; do command -v "$p" >/dev/null 2>&1 || missing="$missing $p"; done
if [ -n "$missing" ]; then
  echo "packages: installing$missing"
  sudo apt-get update -q
  # shellcheck disable=SC2086
  sudo apt-get install -y $missing
else
  echo "packages: git, rsync and gh are installed"
fi

# 2. the tree, root-owned
SRC=""
here=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)
if [ -n "$here" ] && [ -f "$here/.claude-plugin/plugin.json" ]; then SRC="$here"; fi
if [ -z "$SRC" ]; then
  tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
  if command -v git >/dev/null 2>&1; then git clone -q --depth 1 "$REPO" "$tmp/src"
  else mkdir -p "$tmp/src"; curl -fsSL "$REPO/archive/refs/heads/main.tar.gz" | tar -xz -C "$tmp/src" --strip-components=1; fi
  SRC="$tmp/src"
fi
sudo install -d -m 755 -o root -g root "$(dirname "$LOCAL_ROOT")"
sudo rm -rf "$LOCAL_ROOT"
sudo install -d -m 755 -o root -g root "$LOCAL_ROOT"
for d in .claude-plugin scripts skills sudoers bin; do sudo cp -r "$SRC/$d" "$LOCAL_ROOT/"; done
for f in README.md SETUP.md RESTORE.md CLAUDE.md LICENSE; do [ -f "$SRC/$f" ] && sudo cp "$SRC/$f" "$LOCAL_ROOT/"; done
sudo rm -rf "$LOCAL_ROOT/scripts/__pycache__"
sudo chown -R root:root "$LOCAL_ROOT"
sudo chmod -R a+rX,go-w "$LOCAL_ROOT"
sudo chmod 755 "$LOCAL_ROOT"/scripts/*.sh "$LOCAL_ROOT"/scripts/*.py "$LOCAL_ROOT"/bin/*
sudo chmod 644 "$LOCAL_ROOT"/scripts/ghs_lib.py
echo "installed at $LOCAL_ROOT (version $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$LOCAL_ROOT/.claude-plugin/plugin.json"))"

# 3. sudoers
install_sudoers "$LOCAL_ROOT"

# 4. the launcher
sudo ln -sfn "$LOCAL_ROOT/bin/$NAME" /usr/local/bin/$NAME
echo
echo "Done. Go back to Claude Code and say the bootstrap has finished; the setup continues from there."
echo "Another day: $NAME starts Claude Code with the skills loaded (/github-setup, /github-add-module, /github-save, /github-check)."
