#!/bin/sh
# Runs as PUID:PGID (Unraid's nobody:users by default), or as the user selected by Docker.
set -eu

umask "${UMASK:-022}"

# `docker run nfoforge upload ...` means `nfoforge upload ...`; a program's name (sh, frameforge,
# ffprobe) runs that program
if [ "$#" -eq 0 ] || ! command -v "$1" >/dev/null 2>&1; then
    set -- nfoforge "$@"
fi

config_permissions=/usr/local/lib/nfoforge/config_permissions.py
uid=$(id -u)
gid=$(id -g)

if [ "${uid}" != "0" ]; then
    mkdir -p "${HOME}"
    if [ "${1##*/}" = nfoforge ]; then
        python -I "${config_permissions}" check "${uid}" "${gid}"
    fi
    exec "$@"
fi

PUID="${PUID:-99}"
PGID="${PGID:-100}"

# Only provision the image's scratch home. An overridden HOME may be a mounted folder.
if [ "${HOME}" = /tmp/home ]; then
    mkdir -p /tmp/home
    chown -h -- "${PUID}:${PGID}" /tmp/home
fi
if [ "${1##*/}" = nfoforge ]; then
    python -I "${config_permissions}" repair "${PUID}" "${PGID}"
    setpriv --reuid="${PUID}" --regid="${PGID}" --clear-groups -- \
        python -I "${config_permissions}" check "${PUID}" "${PGID}"
fi

exec setpriv --reuid="${PUID}" --regid="${PGID}" --clear-groups -- "$@"
