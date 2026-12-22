"""Where every way of starting NfoForge begins.

The `nfoforge` and `nfoforge-gui` commands, `python -m nfoforge.cli` and
`python -m nfoforge_desktop`, and the two frozen releases all start here, so
the data folder is chosen before anything else is imported. That order is the
point: the logger opens its file in the data folder as it is imported, so a
`--data-dir` read by an interface's own argument parser would come too late.

The desktop app needs Qt, which is an optional install (the `gui` extra); the
command line never does. So the two are released as separate bundles, and the
command line's carries no Qt at all.
"""

from importlib.util import find_spec
import io
from multiprocessing import freeze_support
import os
import sys

from nfoforge.backend.utils.working_dir import PORTABLE_ROOT
from nfoforge.config.paths import data_dir_from_argv, use_data_dir

CLI_EXECUTABLE = "nfoforge-cli"
"""The command line's file name in a release, without its extension. Not
`nfoforge`: Windows file names ignore case, so beside the desktop app's
`NfoForge.exe` it would collide."""

GUI_MISSING = (
    "The desktop app needs Qt, which is not installed. Install it with the "
    "`gui` extra (`uv sync --extra gui` in the source checkout), or use the "
    "command line: nfoforge"
)


def _report(message: str) -> None:
    """Say `message` without Qt, which is what is missing.

    `nfoforge-gui` is a windowed launcher on Windows, which has no console, so
    `sys.stderr` is None there and a native message box is the only way to be
    seen.
    """
    if sys.stderr is not None:
        sys.stderr.write(f"{message}\n")
    elif sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "NfoForge", 0x10)


def _use_system_trust_store() -> None:
    """Verify every TLS connection with the operating system's own verifier.

    Python's `ssl` checks certificates with OpenSSL against whatever roots it
    can read, and on Windows that is a snapshot of the certificate store.
    Windows keeps that store current only when its own verifier asks for a
    root it lacks, which a browser does and OpenSSL never will. A machine
    whose store has gone stale therefore fails with "certificate has expired"
    on hosts that open fine in its browser. `truststore` hands verification
    to the OS (CryptoAPI, Security.framework, or OpenSSL with the system
    store on Linux), so NfoForge trusts exactly what the browser does.

    It works by replacing `ssl.SSLContext`, so it has to come before anything
    that builds a context as it is imported -- aiohttp makes its default
    contexts at import time. A context that disables verification or adds a
    private CA (rTorrent's settings) keeps doing so.
    """
    import truststore

    truststore.inject_into_ssl()


def _use_bundled_tools() -> None:
    """Find the tools that come with the web UI's Windows release: a folder
    each in `tools`, ahead of what else is on the PATH. A profile that names
    its own, or one in the data folder's tools, still comes first."""
    if PORTABLE_ROOT is None:
        return
    tools = PORTABLE_ROOT / "tools"
    folders = [str(p) for p in sorted(tools.glob("*")) if p.is_dir()]
    os.environ["PATH"] = os.pathsep.join([*folders, os.environ.get("PATH", "")])


def _start() -> None:
    # a multiprocessing child re-runs the executable; this is where it takes
    # over, before either interface starts
    freeze_support()
    _use_system_trust_store()
    use_data_dir(data_dir_from_argv(sys.argv[1:]))
    _use_bundled_tools()


def cli() -> None:
    """The command line."""
    _start()
    if sys.stderr is None:
        sys.exit(_cli_without_console())
    from nfoforge.cli.main import main as cli_main

    sys.exit(cli_main())


def _cli_without_console() -> int:
    """The command line under `pythonw`, as NfoForge.exe starts it: there is
    nowhere to print, so what stops it is shown in a message box."""
    said = io.StringIO()
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
    sys.stderr = said
    try:
        from nfoforge.cli.main import main as cli_main

        code = cli_main()
    except SystemExit as stopped:  # argparse, having said why
        code = stopped.code if isinstance(stopped.code, int) else 1
    except Exception as error:
        said.write(f"{type(error).__name__}: {error}")
        code = 1
    if code:
        sys.stderr = None
        _report(said.getvalue().strip() or "NfoForge stopped unexpectedly.")
    return code


def gui() -> None:
    """The desktop app."""
    _start()
    if find_spec("PySide6") is None or find_spec("nfoforge_desktop") is None:
        _report(GUI_MISSING)
        sys.exit(1)
    # the desktop app loads `.env` as it is imported, so nothing else of
    # NfoForge may be imported ahead of it
    from nfoforge_desktop.app import main as gui_main

    gui_main()
