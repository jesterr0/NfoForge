"""Build the web UI's Windows release: a folder that runs from anywhere, and its zip.

    .venv/Scripts/python.exe scripts/build_portable.py [--skip-web] [--no-zip]

    NfoForge.exe    starts the web UI in the tray (scripts/launcher/NfoForge.cs)
    nfoforge.cmd    the command line, in a terminal
    app/            the nfoforge package, assets/ and the built page (web/dist)
    runtime/        a Python of its own with the locked dependencies
    tools/          FrameForge, bdinfo-rs, mkbrr, dovi_tool and hdr10plus_tool
                    (portable_tools.toml)

FFmpeg is not in it: the user has it or gets it. The desktop app is not in it: build.py makes that one. What was built is started
and asked for its page before a zip is made of it.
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
EXTRAS = ("server", "tray", "tui")
CHECK_PORT = 8797

CONSOLE_CMD = """@echo off\r
rem The command line: nfoforge.cmd --help\r
"%~dp0runtime\\python.exe" -I -m nfoforge.cli %*\r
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
    """uv's standalone Python with the locked dependencies; its python.exe."""
    cache = work / "python"
    run("uv", "python", "install", PYTHON, "--install-dir", cache, "--no-bin", "--no-registry")  # fmt: skip
    found = [
        p for p in cache.glob(f"cpython-{PYTHON}.*-windows-x86_64-none") if p.is_dir()
    ]
    if not found:
        sys.exit(f"uv installed no Python {PYTHON} in {cache}")
    newest = max(found, key=lambda p: int(p.name.split("-")[1].split(".")[2]))
    shutil.copytree(newest, runtime)
    # uv marks its Pythons as managed; this copy is ours to install into
    (runtime / "Lib" / "EXTERNALLY-MANAGED").unlink(missing_ok=True)
    python = runtime / "python.exe"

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
    # nothing here draws with Tk or installs packages
    for unused in ("tcl", "Lib/tkinter", "Lib/idlelib", "Lib/ensurepip"):
        shutil.rmtree(runtime / unused, ignore_errors=True)
    for unused in (runtime / "Lib" / "site-packages").glob("pip*"):
        shutil.rmtree(unused)
    # these hold this machine's path to Python, and fail anywhere else
    for script in (runtime / "Scripts").glob("*.exe"):
        script.unlink()
    (runtime / "Lib" / "site-packages" / "nfoforge.pth").write_text(
        f"../../../app\n../../../app/{ENGINE}\n", encoding="ascii"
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


def add_tools(work: Path, tools: Path) -> list[dict[str, Any]]:
    listed = tomllib.loads(
        (ROOT / "scripts" / "portable_tools.toml").read_text("utf-8")
    )["tool"]
    notes = ["# Programs in this folder\n"]
    for tool in listed:
        folder = tools / tool["folder"]
        folder.mkdir(parents=True)
        with zipfile.ZipFile(
            fetch(tool["url"], tool["sha256"], work / "downloads")
        ) as z:
            for wanted in tool["files"]:
                # some zips have everything in one folder named after the release
                name = min(
                    (n for n in z.namelist() if f"/{n}".endswith(f"/{wanted}")),
                    key=len,
                    default=None,
                )
                if name is None:
                    sys.exit(f"{tool['name']}: no {wanted} in its zip")
                with (
                    z.open(name) as source,
                    (folder / Path(wanted).name).open("wb") as out,
                ):
                    shutil.copyfileobj(source, out)
        if text := tool.get("license_file"):
            shutil.copy2(ROOT / "scripts" / text, folder / "LICENSE")
        notes.append(
            f"- **{tool['name']} {tool['version']}** (`{tool['folder']}`), "
            f"{tool['license']}: {tool['source']}"
        )
    (tools / "THIRD_PARTY.md").write_text("\n".join(notes) + "\n", encoding="utf-8")
    return listed


def build_launcher(folder: Path) -> None:
    if not CSC.is_file():
        sys.exit(f"csc.exe was not found at {CSC} (.NET Framework 4, part of Windows)")
    icon = ROOT / "assets" / "images" / "hammer_merged.ico"
    run(CSC, "/nologo", "/optimize", "/target:winexe", f"/win32icon:{icon}",
        f"/out:{folder / 'NfoForge.exe'}", ROOT / "scripts" / "launcher" / "NfoForge.cs")  # fmt: skip
    (folder / "nfoforge.cmd").write_bytes(CONSOLE_CMD.encode("ascii"))


def check(folder: Path, python: Path, tools: list[dict[str, Any]]) -> None:
    """What was built answers, serves its page and has working tools."""
    for tool in tools:
        for name, *arguments in tool["check"]:
            program = folder / "tools" / tool["folder"] / f"{name}.exe"
            subprocess.run(
                [program, *arguments], check=True, capture_output=True, timeout=30
            )
    with tempfile.TemporaryDirectory(prefix="nfoforge-portable-") as data:
        command = [python, "-I", "-m", "nfoforge.cli", "--data-dir", data]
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
    if sys.platform != "win32":
        sys.exit("this release is for Windows, and is built there")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--skip-web", action="store_true", help="use web/dist as it is")
    parser.add_argument("--no-zip", action="store_true", help="leave it a folder")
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
        "unchecked-hash", folder / "runtime" / "Lib", folder / "app")  # fmt: skip
    check(folder, python, tools)
    print(folder)
    if not args.no_zip:
        name = OUT / f"{NAME}-{version()}-windows"
        archive = Path(shutil.make_archive(str(name), "zip", OUT, NAME))
        print(f"{archive} ({archive.stat().st_size / 2**20:.0f} MB)")


if __name__ == "__main__":
    main()
