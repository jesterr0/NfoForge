"""Where every way of starting NfoForge begins.

The `nfoforge` command, `python -m nfoforge.cli` and the releases all start
here, so the data folder is chosen before anything else is imported. That order
is the point: the logger opens its file in the data folder as it is imported,
so a `--data-dir` read by the command line's own argument parser would come too
late.
"""

import io
from multiprocessing import freeze_support
import os
import sys

from nfoforge.backend.utils.working_dir import PORTABLE_ROOT
from nfoforge.config.paths import data_dir_from_argv, use_data_dir

CLI_EXECUTABLE = "nfoforge-cli"
"""The command line's file name in a release, without its extension. Not
`nfoforge`: Windows file names ignore case, so beside the web UI's
`NfoForge.exe` it would collide."""


def _report(message: str) -> None:
    """Say `message` where it is seen: with no console on Windows, `sys.stderr`
    is None and that is a native message box.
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
    # over, before the command line starts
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
