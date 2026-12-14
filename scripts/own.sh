#!/bin/bash
# own.sh (root): the operator's account becomes the owner of /srv/apps and of the modules' code, so that the
# repository can be the operator's. An application installed at first boot belongs to www-data; one installed by
# hand with sudo already belongs to the operator with group www-data, which is the state this leaves everywhere.
#
#   - /srv/apps itself, kernel/, .git and .upstream-git: the operator's;
#   - in each module, what www-data owns becomes operator:www-data with the group given the owner's rights, so the
#     web server can read and write exactly what it could before;
#   - storage/ and logs/ are not touched: they are the web server's, and they are not in the repository;
#   - what another account owns (root) changes owner only.
#
# No arguments. Safe to repeat. The operator is the account that called sudo.
set -euo pipefail
APPS=/srv/apps
if [ "$(id -u)" -ne 0 ]; then
  [ "${MALUOS_GHS_TEST:-}" = 1 ] || { echo "own.sh runs as root (sudo)" >&2; exit 1; }
  echo "test: ownership left as it is"; exit 0
fi
U=${SUDO_USER:-}
[ -n "$U" ] && [ "$U" != root ] && id "$U" >/dev/null 2>&1 || { echo "own.sh: call it with sudo from the operator's account" >&2; exit 1; }
[ -d "$APPS" ] && [ ! -L "$APPS" ] || { echo "own.sh: $APPS is not a directory" >&2; exit 1; }
G=www-data; getent group "$G" >/dev/null || G=$(id -gn "$U")
chown "$U" "$APPS"
n=0
for d in "$APPS"/*/; do
  d=${d%/}; [ -d "$d" ] && [ ! -L "$d" ] || continue
  [ "$(basename "$d")" = kernel ] && continue
  find "$d" \( -path "$d/storage" -o -path "$d/logs" \) -prune -o -user www-data ! -type l -print0 | xargs -0 -r chmod g=u
  find "$d" \( -path "$d/storage" -o -path "$d/logs" \) -prune -o -user www-data -print0 | xargs -0 -r chown -h "$U:$G"
  find "$d" \( -path "$d/storage" -o -path "$d/logs" \) -prune -o ! -user "$U" -print0 | xargs -0 -r chown -h "$U"
  n=$((n+1))
done
for d in "$APPS/kernel" "$APPS/.git" "$APPS/.upstream-git"; do
  [ -d "$d" ] && [ ! -L "$d" ] && chown -R -h "$U" "$d"
done
echo "$APPS and the code of $n application(s) belong to $U (group $G); storage/ and logs/ are still the web server's"
