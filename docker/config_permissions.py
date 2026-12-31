"""Prepare the container's dedicated appdata mount."""

import os
from pathlib import Path
import re
import stat
import sys
import tempfile

CONFIG = Path("/config")
DIRECTORIES = {
    "cache",
    "config",
    "cookies",
    "logs",
    "templates",
    "plugins",
    "rclone",
    "tools",
    "apps",
    "jobs",
    "frameforge_indexes",
    "migration-conflicts",
}
FILES = {
    "layout.json",
    "auth.json",
    "api-key.json",
    "folders.json",
    "web-ui.lock",
    "web-ui.url",
}
WORKSPACE = {"jobs", "processing", "frameforge_indexes"}
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def nested_mounts():
    # Device numbers alone cannot distinguish a bind mount on the same filesystem.
    with open("/proc/self/mountinfo", "rb") as info:
        return {
            Path(
                os.fsdecode(
                    re.sub(
                        rb"\\([0-7]{3})",
                        lambda m: bytes([int(m[1], 8)]),
                        line.split()[4],
                    )
                )
            )
            for line in info
        }


def repair_directory(folder, descriptor, owner, mounts):
    current = os.fstat(descriptor)
    if (current.st_uid, current.st_gid) != owner:
        os.fchown(descriptor, *owner)

    with os.scandir(descriptor) as entries:
        for entry in entries:
            path = folder / entry.name
            if path in mounts:
                continue
            if folder == CONFIG and entry.name not in DIRECTORIES | FILES | {
                "workspace"
            }:
                continue
            if folder == CONFIG / "workspace" and entry.name not in WORKSPACE:
                continue
            try:
                repair_entry(entry, path, descriptor, owner, mounts)
            except FileNotFoundError:
                # An atomic save or cleanup can remove an entry during startup.
                continue
            except OSError as error:
                if error.filename and os.path.isabs(error.filename):
                    raise
                raise OSError(error.errno, error.strerror, str(path)) from error


def repair_entry(entry, path, parent, owner, mounts):
    if entry.is_dir(follow_symlinks=False) and not (
        path.parent == CONFIG and entry.name in FILES
    ):
        descriptor = os.open(entry.name, DIR_FLAGS, dir_fd=parent)
        try:
            repair_directory(path, descriptor, owner, mounts)
        finally:
            os.close(descriptor)
    elif entry.is_file(follow_symlinks=False) and not (
        path.parent == CONFIG and entry.name not in FILES
    ):
        current = entry.stat(follow_symlinks=False)
        if current.st_nlink != 1 or (current.st_uid, current.st_gid) == owner:
            return
        descriptor = os.open(
            entry.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent
        )
        try:
            current = os.fstat(descriptor)
            if stat.S_ISREG(current.st_mode) and current.st_nlink == 1:
                os.fchown(descriptor, *owner)
        finally:
            os.close(descriptor)


def check():
    for relative in (".", "config", "config/profiles", "config/user", "cookies"):
        path = CONFIG / relative
        if relative != "." and not path.exists():
            continue
        if path.resolve() != path:
            raise PermissionError(f"{path} must be a directory inside {CONFIG}")
        with tempfile.NamedTemporaryFile(dir=path, prefix=".nfoforge-write-test-"):
            pass


def main():
    action, uid, gid = sys.argv[1:]
    try:
        if action == "repair":
            CONFIG.mkdir(exist_ok=True)
            descriptor = os.open(CONFIG, DIR_FLAGS)
            try:
                repair_directory(
                    CONFIG, descriptor, (int(uid), int(gid)), nested_mounts()
                )
            finally:
                os.close(descriptor)
        else:
            check()
    except (OSError, ValueError) as error:
        print(
            f"NfoForge cannot prepare {CONFIG} for UID {uid} and GID {gid}. {error}\n"
            "Mount /config read-write and grant that UID and GID access to the "
            "host appdata folder. Check PUID and PGID or the Docker --user setting.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
