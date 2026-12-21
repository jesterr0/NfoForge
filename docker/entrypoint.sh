#!/bin/sh
# Runs the command as PUID:PGID (Unraid's nobody:users by default), so what NfoForge writes to
# /config and /data belongs to that user and not to root. Run with --user to skip this.
set -eu

umask "${UMASK:-022}"

# `docker run nfoforge upload ...` means `nfoforge upload ...`; a program's name (sh, frameforge,
# ffprobe) runs that program
if [ "$#" -eq 0 ] || ! command -v "$1" >/dev/null 2>&1; then
    set -- nfoforge "$@"
fi

if [ "$(id -u)" != "0" ]; then
    # already a chosen user (docker run --user): nothing to change
    mkdir -p "${HOME}"
    exec "$@"
fi

PUID="${PUID:-99}"
PGID="${PGID:-100}"

# HOME is scratch (/tmp/home), not part of the data folder
mkdir -p /config "${HOME}"
# only the top of /config: a big tree the user filled by hand is theirs to own
chown "${PUID}:${PGID}" /config "${HOME}"

exec setpriv --reuid="${PUID}" --regid="${PGID}" --clear-groups -- "$@"
