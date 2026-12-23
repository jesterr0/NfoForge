# Install

Run from [Release](#run-from-release) or [Run From Source](#run-from-source).

## Run From Release

1. Download the latest [release](https://github.com/jesterr0/NfoForge/releases) for your operating system.
2. Extract the contents of the release.
3. Run **NfoForge.exe** (Windows) or `./nfoforge` (Linux and macOS) for the web UI, or `nfoforge-cli` for the command line.

| Download | What it is |
| --- | --- |
| `NfoForge-Web-<version>-<system>` | The [web UI](../web-ui/web-ui.md#start-it), which runs in your browser, for Windows, macOS (Apple silicon) and Linux. It has the command line in it too |
| `NfoForge-CLI-<version>-<system>` | The [command line](../cli/command-line.md), for Windows, macOS and Linux |

For a server or a NAS there is a [Docker image](../cli/docker.md) with both.

The desktop app of earlier versions is gone; the web UI does its work, with the same settings.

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
    uv sync --locked --extra server --extra tui
    ```

    On macOS or Linux:

    ```sh
    URLLIB3_NO_OVERRIDE=1 uv sync --locked --extra server --extra tui
    ```

    The `server` extra is what the web UI needs, and `tui` is the
    [command line](../cli/command-line.md)'s full-screen interface. The web
    page itself is built with Node: run `npm ci` and `npm run build` in `web`.
    Use
    `uv sync --locked --all-extras` instead when you also need every optional
    extra. The extras control which optional dependencies are installed; they
    do not replace the environment variable above.

4. Start the application.

    ```sh
    uv run nfoforge serve --open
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

The web UI and the command line use the same folder, so a profile set up in one works in the other.

### Keeping Them Somewhere Else

For a portable release or a single launch, use these options. Both work for the web UI and the command line alike.

**Portable mode.** Create a folder named `data` beside the NfoForge executable. That release then keeps everything in it instead. Nothing is written beside a release unless you create the folder, and removing it goes back to the usual location.

The web UI's download has the command line in it too, as `nfoforge.cmd` on Windows and `nfoforge` elsewhere, and both use the same `data` folder.

!!! warning "Keep the `data` folder when you upgrade" In portable mode your settings live inside the release folder. When you replace a release, move its `data` folder into the new one rather than deleting the old folder.

**For one launch.** Pass `--data-dir PATH`:

```sh
nfoforge-cli --data-dir /config upload ...
nfoforge-cli --data-dir D:\nfoforge-data upload ...
```

This is the one to use in a container or a script. It takes priority over portable mode, and the folder is created if it does not exist.

Either way, the folder starts empty. To bring your existing settings across, copy the contents of your current data folder into it before the first launch.

### Moving Your Data for Good

To keep your data on another drive, quit NfoForge, copy the data folder there, and name it in a file called `location.toml` in the default location above:

```toml
data_dir = 'E:\nfoforge'
plugins_dir = 'E:\nfoforge-plugins' # optional: the plugins folder on its own
```

Both are whole paths to folders that exist. The desktop app wrote this file when you moved your data in its Settings, and it is still followed. If a folder is missing, for example because its drive is not connected, NfoForge says so instead of starting with an empty one. Settings that name paths inside the old folder, such as the working directory and tools, have to be changed by hand.

`--data-dir` takes priority over portable mode, and both take priority over this file.
