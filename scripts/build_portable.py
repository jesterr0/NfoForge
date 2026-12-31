"""Build the web UI's release for the system this runs on: a folder that runs from anywhere, and its archive.

    .venv/Scripts/python.exe scripts/build_portable.py [--skip-web] [--no-archive]

    NfoForge.exe    Windows: starts the web UI in the tray (scripts/launcher/NfoForge.cs)
    nfoforge.cmd    Windows: the command line, in a terminal
    nfoforge        Linux and macOS: the web UI, or the command line when given a command
    app/            the nfoforge package, assets/ and the built page (web/dist)
    runtime/        a Python of its own with the locked dependencies
    tools/          FrameForge, bdinfo-rs, mkbrr, dovi_tool, hdr10plus_tool and rclone
                    (portable_tools.toml)

FFmpeg is not in it: the user has it or gets it. What was built is started and asked for its page before an archive is made of it.
"""

# ruff: noqa: S310, S603 (fixed https addresses and commands)
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
from typing import Any
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "portable"
NAME = "NfoForge-Web"
PYTHON = "3.13"
ENGINE = "packages/nfotokens/src"
CSC = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
SYSTEM = {"win32": "windows", "linux": "linux", "darwin": "macos"}.get(sys.platform, "")
WINDOWS = SYSTEM == "windows"
# the tray icon is only for Windows, whose launcher starts it
EXTRAS = ("server", "tray", "tui") if WINDOWS else ("server", "tui")
EXE = ".exe" if WINDOWS else ""
CHECK_PORT = 8797

CONSOLE_CMD = """@echo off\r
rem The command line: nfoforge.cmd --help\r
"%~dp0runtime\\python.exe" -I -m nfoforge.cli %*\r
"""

UNIX_SCRIPT = """#!/bin/sh
# With nothing after it, the web UI, opened in the browser. Otherwise the command line: ./nfoforge --help
self=$0
while [ -L "$self" ]; do
    target=$(readlink "$self")
    case $target in
        /*) self=$target ;;
        *) self=$(dirname "$self")/$target ;;
    esac
done
here=$(cd "$(dirname "$self")" && pwd -P)
[ "$#" -gt 0 ] || set -- serve --open
exec "$here/runtime/bin/python3" -I -m nfoforge.cli "$@"
"""


def run(
    *command: str | Path, cwd: Path = ROOT, env: dict[str, str] | None = None
) -> None:
    print(">", " ".join(str(part) for part in command), flush=True)
    subprocess.run(
        [str(part) for part in command],
        cwd=cwd,
        check=True,
        env=os.environ | (env or {}),
    )


def version() -> str:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    return project["version"]


def build_page() -> None:
    npm = shutil.which("npm")
    if not npm:
        sys.exit("npm was not found; it builds the page (or pass --skip-web)")
    run(npm, "ci", cwd=ROOT / "web")
    run(npm, "run", "build", cwd=ROOT / "web")


def copy_app(app: Path) -> None:
    """Only what git tracks: nothing private lying in the checkout goes along."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "nfoforge", "assets", ENGINE],  # noqa: S607
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout.decode("utf-8")
    for name in filter(None, listed.split("\0")):
        source = ROOT / name
        if source.is_file():
            target = app / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    shutil.copytree(ROOT / "web" / "dist", app / "web" / "dist")
    (app / "portable-release").touch()  # working_dir.PORTABLE_MARKER


def install_python(work: Path, runtime: Path) -> Path:
    """uv's standalone Python with the locked dependencies; its executable."""
    cache = work / "python"
    run("uv", "python", "install", PYTHON, "--install-dir", cache, "--no-bin", "--no-registry")  # fmt: skip
    found = [p for p in cache.glob(f"cpython-{PYTHON}.*-{SYSTEM}-*") if p.is_dir()]
    if not found:
        sys.exit(f"uv installed no Python {PYTHON} in {cache}")
    newest = max(found, key=lambda p: int(p.name.split("-")[1].split(".")[2]))
    shutil.copytree(newest, runtime, symlinks=True)
    # uv marks its Pythons as managed; this copy is ours to install into
    lib = runtime / ("Lib" if WINDOWS else f"lib/python{PYTHON}")
    (lib / "EXTERNALLY-MANAGED").unlink(missing_ok=True)
    python = runtime / ("python.exe" if WINDOWS else "bin/python3")

    locked = work / "requirements.txt"
    extras = [part for extra in EXTRAS for part in ("--extra", extra)]
    run("uv", "export", "--locked", "--no-dev", *extras, "--no-emit-workspace", "--quiet", "--output-file", locked)  # fmt: skip
    # beside urllib3 instead of over it, as `uv sync` does (pyproject, [tool.uv])
    run(
        "uv", "pip", "install", "--python", python, "--link-mode", "copy",
        "--no-config",  # its constraint has no hash; the list pins that package
        "--require-hashes", "--no-binary", "urllib3-future", "--requirement", locked,
        env={"URLLIB3_NO_OVERRIDE": "1"},
    )  # fmt: skip
    # nothing here draws with Tk, installs packages or is compiled against it
    unused = [lib / name for name in ("tkinter", "idlelib", "ensurepip")]
    unused += (lib / "site-packages").glob("pip*")
    if WINDOWS:
        unused.append(runtime / "tcl")
    else:
        unused += [runtime / "include", runtime / "share"]
        unused += [
            p
            for name in (
                "tcl*",
                "tk*",
                "itcl*",
                "thread*",
                "libtcl*",
                "libtk*",
                "pkgconfig",
            )
            for p in (runtime / "lib").glob(name)
        ]
    for path in unused:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
    # these hold this machine's path to Python, and fail anywhere else
    if WINDOWS:
        scripts = list((runtime / "Scripts").glob("*.exe"))
    else:
        scripts = [
            p
            for p in (runtime / "bin").iterdir()
            if p.name not in ("python", "python3", f"python{PYTHON}")
        ]
    for script in scripts:
        script.unlink()
    up = os.path.relpath(runtime.parent, lib / "site-packages").replace(os.sep, "/")
    (lib / "site-packages" / "nfoforge.pth").write_text(
        f"{up}/app\n{up}/app/{ENGINE}\n", encoding="ascii"
    )
    return python


def fetch(url: str, sha256: str, cache: Path) -> Path:
    cache.mkdir(parents=True, exist_ok=True)
    file = cache / url.rsplit("/", 1)[1]
    if not file.is_file():
        print("fetching", url, flush=True)
        part = file.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=60) as reply, part.open("wb") as out:
            shutil.copyfileobj(reply, out)
        part.replace(file)
    with file.open("rb") as handle:
        found = hashlib.file_digest(handle, "sha256").hexdigest()
    if found != sha256:
        file.unlink()
        sys.exit(f"{url} is not the file expected (sha256 {found})")
    return file


def unpacked(archive: Path) -> dict[str, bytes]:
    """The files of a zip or tar.gz, by their path in it."""
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            return {name: z.read(name) for name in z.namelist()}
    with tarfile.open(archive) as tar:
        return {
            member.name: file.read()
            for member in tar
            if member.isfile() and (file := tar.extractfile(member))
        }


def add_tools(work: Path, tools: Path) -> list[dict[str, Any]]:
    listed = tomllib.loads(
        (ROOT / "scripts" / "portable_tools.toml").read_text("utf-8")
    )["tool"]
    notes = ["# Programs in this folder\n"]
    for tool in listed:
        folder = tools / tool["folder"]
        folder.mkdir(parents=True)
        pin = tool[SYSTEM]
        held = unpacked(fetch(pin["url"], pin["sha256"], work / "downloads"))
        program = tool["program"] + EXE
        for wanted in (program, *tool.get("files", ())):
            # some have everything in one folder named after the release
            name = min(
                (n for n in held if f"/{n}".endswith(f"/{wanted}")),
                key=len,
                default=None,
            )
            if name is None:
                sys.exit(f"{tool['name']}: no {wanted} in its archive")
            (folder / wanted).write_bytes(held[name])
        (folder / program).chmod(0o755)
        if text := tool.get("license_file"):
            shutil.copy2(ROOT / "scripts" / text, folder / "LICENSE")
        notes.append(
            f"- **{tool['name']} {tool['version']}** (`{tool['folder']}`), "
            f"{tool['license']}: {tool['source']}"
        )
    (tools / "THIRD_PARTY.md").write_text("\n".join(notes) + "\n", encoding="utf-8")
    return listed


def build_launcher(folder: Path) -> None:
    if not WINDOWS:
        script = folder / "nfoforge"
        script.write_bytes(UNIX_SCRIPT.encode("ascii"))
        script.chmod(0o755)
        return
    if not CSC.is_file():
        sys.exit(f"csc.exe was not found at {CSC} (.NET Framework 4, part of Windows)")
    icon = ROOT / "assets" / "images" / "hammer_merged.ico"
    run(CSC, "/nologo", "/optimize", "/target:winexe", f"/win32icon:{icon}",
        f"/out:{folder / 'NfoForge.exe'}", ROOT / "scripts" / "launcher" / "NfoForge.cs")  # fmt: skip
    (folder / "nfoforge.cmd").write_bytes(CONSOLE_CMD.encode("ascii"))


def check(folder: Path, python: Path, tools: list[dict[str, Any]]) -> None:
    """What was built answers, serves its page and has working tools."""
    for tool in tools:
        program = folder / "tools" / tool["folder"] / (tool["program"] + EXE)
        subprocess.run(
            [program, tool["check"]], check=True, capture_output=True, timeout=30
        )
    # a library MediaInfo misses shows only once it is loaded
    run(python, "-I", "-c", "from pymediainfo import MediaInfo; assert MediaInfo.can_parse()")  # fmt: skip
    with tempfile.TemporaryDirectory(prefix="nfoforge-portable-") as data:
        start = (
            [python, "-I", "-m", "nfoforge.cli"] if WINDOWS else [folder / "nfoforge"]
        )
        command = [*start, "--data-dir", data]
        run(*command, "--no-input", "setup", "--no-import", cwd=Path(data))
        server = subprocess.Popen(
            [*command, "serve", "--port", str(CHECK_PORT)], cwd=data
        )
        try:
            url = f"http://127.0.0.1:{CHECK_PORT}"
            for _ in range(60):
                try:
                    with urllib.request.urlopen(
                        f"{url}/api/health", timeout=2
                    ) as reply:
                        health = json.load(reply)
                    break
                except OSError:
                    if server.poll() is not None:
                        sys.exit("the built server stopped as it started")
                    time.sleep(0.5)
            else:
                sys.exit("the built server did not answer")
            with urllib.request.urlopen(url, timeout=5) as reply:
                page = reply.read().decode("utf-8")
            with urllib.request.urlopen(f"{url}/api/profiles", timeout=5) as reply:
                where = json.load(reply)["paths"]["data_folder"]
        finally:
            server.terminate()
            server.wait(timeout=20)
        if health["version"] != version() or "/assets/" not in page:
            sys.exit(f"the built server is not this one: {health}")
        if Path(where).resolve() != Path(data).resolve():
            sys.exit(f"the built server used {where}")
    print("checked: tools, command line, server and page")


def main() -> None:
    if not SYSTEM:
        sys.exit(f"there is no release for {sys.platform}")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--skip-web", action="store_true", help="use web/dist as it is")
    parser.add_argument("--no-archive", action="store_true", help="leave it a folder")
    args = parser.parse_args()

    folder = OUT / NAME
    work = OUT / "work"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    work.mkdir(exist_ok=True)
    if not args.skip_web:
        build_page()
    if not (ROOT / "web" / "dist" / "index.html").is_file():
        sys.exit("web/dist holds no built page")

    copy_app(folder / "app")
    python = install_python(work, folder / "runtime")
    tools = add_tools(work, folder / "tools")
    build_launcher(folder)
    for name in ("README.md", "CHANGELOG.md", "LICENSE"):
        shutil.copy2(ROOT / name, folder / name)
    # Compiled now, so that the first start is not the slow one. Never compared
    # with the files' times, which a zip rounds.
    run(python, "-I", "-m", "compileall", "-q", "-j", "4", "--invalidation-mode",
        "unchecked-hash", folder / "runtime" / ("Lib" if WINDOWS else "lib"), folder / "app")  # fmt: skip
    check(folder, python, tools)
    print(folder)
    if not args.no_archive:
        name = OUT / f"{NAME}-{version()}-{SYSTEM}"
        # a zip loses which files are programs and links
        kind = "zip" if WINDOWS else "gztar"
        archive = Path(shutil.make_archive(str(name), kind, OUT, NAME))
        print(f"{archive} ({archive.stat().st_size / 2**20:.0f} MB)")


if __name__ == "__main__":
    main()
