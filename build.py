import os
from pathlib import Path
import re
import shutil
from subprocess import run
import sys

from stdlib_list import stdlib_list

from nfoforge.backend.utils.get_os_executable_ext import get_executable_string_by_os
from nfoforge.launcher import CLI_EXECUTABLE


def get_std_lib() -> list:
    """Return all standard library modules removing 'this' and 'antigravity'"""
    standard_lib = stdlib_list()
    standard_lib.remove("this")
    standard_lib.remove("antigravity")
    return standard_lib


def modify_spec_file(spec_file_path: Path, hiddenimports: list):
    # open the spec file and read the contents
    with open(spec_file_path) as spec_file:
        spec_content = spec_file.read()

    # find the hiddenimports list in the spec file
    hiddenimports_str = "hiddenimports=[]"
    hiddenimports_line = f"hiddenimports={hiddenimports}"

    # modify the spec file content by replacing the old hiddenimports list with the new one
    spec_content = spec_content.replace(hiddenimports_str, hiddenimports_line)

    # write the modified spec content back to the spec file
    with open(spec_file_path, "w") as spec_file:
        spec_file.write(spec_content)


def get_site_packages() -> Path:
    output = run(  # noqa: S603 - fixed argv, no shell, maintainer-run build script
        ["uv", "pip", "show", "babelfish"],  # noqa: S607 - "uv" resolved via PATH by design
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    get_location = re.search(r"Location: (.+)\n", output, flags=re.MULTILINE)
    if not get_location:
        raise FileNotFoundError("Can not detect site packages")
    return Path(get_location.group(1))


def build_app(folder_name: str, include_std_lib: bool):
    # change directory to the project's root directory
    project_root = Path(__file__).parent
    os.chdir(project_root)

    # ensure we're in a virtual env, if we are, install the build extra
    if sys.prefix == sys.base_prefix:
        raise Exception("You must activate your virtual environment first")
    else:
        check_packages = run(  # noqa: S603 - fixed argv, no shell, maintainer-run build script
            ["uv", "sync", "--locked", "--extra", "build"],  # noqa: S607 - "uv" resolved via PATH by design
            check=True,
            text=True,
        )
        if check_packages.returncode != 0:
            raise Exception("Failed to sync packages with UV")

    # pyinstaller build folder
    pyinstaller_folder = project_root / folder_name

    # delete the old build folder if it exists
    shutil.rmtree(pyinstaller_folder, ignore_errors=True)

    # create a folder for the PyInstaller output
    pyinstaller_folder.mkdir(exist_ok=True)

    # define paths before changing directory
    entry = project_root / "nfoforge" / "cli" / "__main__.py"
    icon_path = project_root / "assets" / "images" / "hammer_merged.ico"
    site_packages = get_site_packages()
    babel_fish = site_packages / "babelfish"
    guessit = site_packages / "guessit"

    # read-only files the release ships; nothing the user owns lives here, so
    # there is no stripping pass to run afterwards
    assets = project_root / "assets"

    options = [
        "-c",
        f"--icon={icon_path}",
        f"--add-data={assets}:assets",
        f"--add-data={babel_fish}:./babelfish",
        f"--add-data={guessit}:./guessit",
        # all of the token engine: a plugin may import a part NfoForge does not
        "--collect-submodules",
        "nfotokens",
        "--collect-data",
        "nfotokens",
        # setuptools is in the build environment, so pkg_resources gets
        # collected and a PyInstaller startup hook imports it at every
        # launch, printing a deprecation warning to the command line's
        # console. Nothing NfoForge runs uses it.
        "--exclude-module",
        "pkg_resources",
        "--contents-directory",
        "bundle-cli",
    ]

    # change directory so PyInstaller outputs all of its files in its own folder
    os.chdir(pyinstaller_folder)

    spec = _make_spec(
        CLI_EXECUTABLE, entry, options, get_std_lib() if include_std_lib else []
    )
    built = run(  # noqa: S603 - fixed argv, no shell, maintainer-run build script
        ["uv", "run", "pyinstaller", "--noconfirm", str(spec)],  # noqa: S607 - "uv" resolved via PATH by design
    )

    # change directory back to the original directory
    os.chdir(project_root)

    # bail out loudly rather than reporting success for a folder with no
    # executable in it - a failed PyInstaller run must fail the build (and CI)
    if built.returncode != 0:
        raise RuntimeError("PyInstaller failed")
    executable = f"{CLI_EXECUTABLE}{get_executable_string_by_os()}"
    path = pyinstaller_folder / "dist" / CLI_EXECUTABLE / executable
    if not path.is_file():
        raise FileNotFoundError(
            f"PyInstaller reported success but the expected executable is "
            f"missing: {path}"
        )
    return f"\nSuccess!\nCommand line: {path}"


def _make_spec(
    name: str, entry: Path, options: list[str], hiddenimports: list[str]
) -> Path:
    """Generate `<name>.spec` in the current folder, naming `hiddenimports`."""
    run(  # noqa: S603 - fixed argv, no shell, maintainer-run build script
        ["uv", "run", "pyi-makespec", *options, "--name", name, str(entry)],  # noqa: S607 - "uv" resolved via PATH by design
        check=True,
    )
    spec = Path.cwd() / f"{name}.spec"
    modify_spec_file(spec, hiddenimports)
    return spec


if __name__ == "__main__":
    print("Building release...")
    build_full = build_app("pyinstaller_build_full", True)
    print(build_full)
