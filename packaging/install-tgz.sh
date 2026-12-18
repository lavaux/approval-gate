#!/bin/sh
# Install this tarball's tree (built for /usr/local) and print the next step.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
if [ "$(id -u)" -ne 0 ]; then
  echo "run as root: sudo $0" >&2
  exit 1
fi
cp -a "$here/usr" /
echo "installed under /usr/local."
echo "as your user: systemctl --user daemon-reload && systemctl --user enable --now approval-gate"
