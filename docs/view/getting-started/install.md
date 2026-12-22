# Install

Run from [Release](#run-from-release) or [Run From Source](#run-from-source).

## Run From Release

1. Download the latest [release](https://github.com/jesterr0/NfoForge/releases) for your operating system.
2. Extract the contents of the release.
3. Execute **NfoForge**.

There are three downloads for Windows: the desktop app (`NfoForge-<version>-windows.zip`), the command line (`NfoForge-CLI-…`) and the new [web UI](../web-ui/web-ui.md#windows) (`NfoForge-Web-…`), which runs in your browser.

!!! info "Already using an older version?" From 1.2.0 onward your settings and data live outside the application folder, so replacing a release leaves them alone. The first launch offers to bring your existing settings across. See [Upgrading](upgrading.md).

## Run From Source

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/).

<!--prettier-ignore-start -->

2. Install Python with uv if not already installed.  

    !!! question "What version of Python?"
        Refer to the **requires-python** value in [`pyproject.toml`](https://github.com/jesterr0/NfoForge/blob/main/pyproject.toml) to see the supported Python range.

    ```sh
    uv python install 3.12
    ```

3. Configure the HTTP dependencies, then create a virtual environment and install the locked runtime dependencies.

    NfoForge uses both Requests-based clients and Niquests. The project keeps their
    HTTP transports in separate namespaces, so `URLLIB3_NO_OVERRIDE` must be set
    before `uv sync` installs `urllib3-future`.

    On Windows PowerShell:

    ```powershell
    $env:URLLIB3_NO_OVERRIDE = "1"
    uv sync --locked --extra gui
    ```

    On macOS or Linux:

    ```sh
    URLLIB3_NO_OVERRIDE=1 uv sync --locked --extra gui
    ```

    The `gui` extra is Qt, which the desktop app needs. Leave it out on a
    server where you only want the [command line](../cli/command-line.md),
    and add the `tui` extra there for its full-screen interface. Use
    `uv sync --locked --all-extras` instead when you also need every optional
    extra. The extras control which optional dependencies are installed; they
    do not replace the environment variable above.

4. Start the application.

    ```sh
    uv run nfoforge-gui
    ```

### Updating the locked HTTP dependencies

The lockfile must keep `urllib3-future` at version `2.14.900` or newer. That
release fixed installation-order problems that could mix the `urllib3` and
`urllib3-future` package files in a fresh environment. When intentionally
refreshing this transitive dependency, run:

```sh
uv lock --upgrade-package urllib3-future
```

Commit the resulting `uv.lock`, and keep `URLLIB3_NO_OVERRIDE=1` set before the
next `uv sync`. See the [`urllib3.future` cohabitation guidance](https://github.com/jawah/urllib3.future)
for the upstream rationale.
    
<!--prettier-ignore-end -->

## Where Your Settings Are Kept

NfoForge keeps your profiles, templates, cookies, plugins, tools and saved jobs in a folder of your own, separate from the application:

| System  | Location                                 |
| ------- | ---------------------------------------- |
| Windows | `%LOCALAPPDATA%\nfoforge`                |
| macOS   | `~/Library/Application Support/nfoforge` |
| Linux   | `~/.local/share/nfoforge`                |

A source checkout uses `nfoforge-dev` in the same place, so running from source never shares data with an installed release.

The desktop app and the command line use the same folder, so a profile set up in one works in the other.

### Keeping Them Somewhere Else

For a portable release or a single launch, use these options. Both work for the desktop app and the command line alike.

**Portable mode.** Create a folder named `data` beside the NfoForge executable (on macOS, beside `NfoForge.app`). That release then keeps everything in it instead. Nothing is written beside a release unless you create the folder, and removing it goes back to the usual location.

The command line is a separate download. To have both use the same portable folder, unpack the command line into the same folder as the desktop app; their files do not overlap.

!!! warning "Keep the `data` folder when you upgrade" In portable mode your settings live inside the release folder. When you replace a release, move its `data` folder into the new one rather than deleting the old folder.

**For one launch.** Pass `--data-dir PATH`:

```sh
NfoForge --data-dir D:\nfoforge-data
nfoforge-cli --data-dir /config upload ...
```

This is the one to use in a container or a script. It takes priority over portable mode, and the folder is created if it does not exist.

Either way, the folder starts empty. To bring your existing settings across, copy the contents of your current data folder into it before the first launch.

### Moving Your Data from Settings

To keep your data on another drive, use the change button beside **Data Folder** in **Settings -> General**:

- **An empty folder:** NfoForge copies your data into it and restarts using it. Settings that name paths inside the old folder, such as the working directory and tools, are updated to match. Generated run output is not copied. Your old folder is left as it was, so remove it yourself once the new one works.
- **A folder that already holds NfoForge data:** NfoForge uses that data as it is and copies nothing.

The plugins folder can be moved separately with the same button in **Settings -> Plugins**. Plugin settings and credentials stay in the data folder.

Your choices are saved in `location.toml` in the default location above, which is the one file that never moves. If a chosen folder is missing at launch, for example because its drive is not connected, NfoForge asks before doing anything else. You can retry, go back to the default folders, or quit.

An explicit `--data-dir` takes priority over portable mode. Both take priority over saved Settings folder choices, including the plugins folder.
