"""`nfoforge serve --tray`: the web UI behind a tray icon.

The server runs on the main thread and the icon beside it. The icon opens the
page and, on Windows, saves whether other devices may reach it from the next
start on. Quit and Ctrl+C end everything. pystray is the `tray` extra.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import sys
import threading
import time
from typing import Any, cast
import webbrowser

from PIL import Image
import uvicorn

from nfoforge.backend.update_checker import Release
from nfoforge.backend.utils.working_dir import asset_root
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.server.profiles import ProfileNotFound, ProfileUnavailable
from nfoforge.server.updates import CHECK_SECONDS

NETWORK_TITLE = "NfoForge network access"
QUIT_TITLE = "Quit NfoForge"
UPDATE_TITLE = "NfoForge update"


def app_icon() -> Image.Image:
    return Image.open(asset_root() / "images" / "hammer_merged.ico").convert("RGBA")


def _message_box(title: str, text: str, *, confirm: bool = False) -> bool:
    """A Windows message box in front of other windows. Whether OK was pressed."""
    if sys.platform != "win32":
        return True
    import ctypes

    ok_cancel, warning, information = 0x1, 0x30, 0x40
    foreground, topmost, ok = 0x10000, 0x40000, 1
    kind = ok_cancel | warning if confirm else information
    show = ctypes.windll.user32.MessageBoxW
    return show(None, text, title, kind | foreground | topmost) == ok


class _Dialogs:
    """Shows one message box at a time, each on a thread of its own.

    A box shown from a click on the icon keeps the icon clickable under it, so
    a second click would open the same box again over the first. That click
    brings the open one to the front instead.
    """

    def __init__(self) -> None:
        self._open = threading.Lock()
        self._title = ""

    def show(self, title: str, action: Callable[[], None]) -> None:
        if not self._open.acquire(blocking=False):
            self._bring_forward()
            return
        self._title = title

        def run() -> None:
            try:
                action()
            except Exception as error:
                LOG.error(LOG.LOG_SOURCE.BE, f"Tray: {title}: {error}")
            finally:
                self._open.release()

        threading.Thread(target=run, name="nfoforge-tray-dialog", daemon=True).start()

    def _bring_forward(self) -> None:
        if sys.platform != "win32":
            return
        import ctypes

        user32 = ctypes.windll.user32
        user32.FindWindowW.restype = ctypes.c_void_p
        if window := user32.FindWindowW(None, self._title):
            user32.SetForegroundWindow(ctypes.c_void_p(window))


def toggle_network_access(preference: Path) -> None:
    """Ask, then save the choice for the next start as an empty file."""
    try:
        if preference.is_file():
            preference.unlink(missing_ok=True)
            _message_box(
                NETWORK_TITLE,
                "Network access will be off the next time you start NfoForge.\n\n"
                "Quit and reopen NfoForge when you're ready.",
            )
        elif _message_box(
            NETWORK_TITLE,
            "Allow access from other devices? Unless you set a login (Settings > "
            "Login), anyone who can reach its port can use NfoForge with your "
            "trackers and browse the files on this PC. Enable this only on a "
            "network you trust.\n\n"
            "OK turns it on the next time you start NfoForge: quit and reopen it "
            "when you're ready. Windows may then ask whether to allow it through "
            "the firewall.",
            confirm=True,
        ):
            preference.parent.mkdir(parents=True, exist_ok=True)
            preference.touch()
    except OSError as error:
        LOG.error(LOG.LOG_SOURCE.BE, f"Network access was not saved: {error}")
        _message_box(NETWORK_TITLE, f"The choice could not be saved.\n\n{error}")


def _steady_menu(icon: Any) -> None:
    """pystray's right-click menu on Windows, with the message Windows wants
    after it (KB135788). Without it, the next menu may close or drop its click.
    Left alone when pystray is not built as expected."""
    if sys.platform != "win32":
        return
    import ctypes
    import ctypes.wintypes as wintypes

    try:
        from pystray._util import win32

        original = icon._on_notify
        handlers = icon._message_handlers
    except (ImportError, AttributeError):
        return

    def on_notify(wparam: int, lparam: int) -> int:
        if lparam != win32.WM_RBUTTONUP or not icon._menu_handle:
            return original(wparam, lparam)
        # or the menu does not close when something else is clicked
        win32.SetForegroundWindow(icon._hwnd)
        point = wintypes.POINT()
        win32.GetCursorPos(ctypes.byref(point))
        menu, callbacks = icon._menu_handle
        flags = win32.TPM_RIGHTALIGN | win32.TPM_BOTTOMALIGN | win32.TPM_RETURNCMD
        index = win32.TrackPopupMenuEx(
            menu, flags, point.x, point.y, icon._menu_hwnd, None
        )
        win32.PostMessage(icon._hwnd, 0, 0, 0)  # WM_NULL
        if index > 0:
            callbacks[index - 1](icon)
        return 0

    handlers[win32.WM_NOTIFY] = on_notify


class _UpdateItem:
    """The menu's line for a newer version: absent until there is one."""

    def __init__(self, app: Any, dialogs: _Dialogs) -> None:
        self._app = app
        self._dialogs = dialogs
        self.found: Release | None = None

    def watch(self, icon: Any) -> None:
        """Look now and then, for as long as the program runs."""

        def run() -> None:
            while True:
                try:
                    found = self._look()
                    if found and found != self.found:
                        icon.notify(f"NfoForge {found.version} is out", "NfoForge")
                    self.found = found
                    icon.update_menu()
                except Exception as error:  # a notification is not worth more
                    LOG.warning(LOG.LOG_SOURCE.BE, f"Looking for updates: {error}")
                time.sleep(CHECK_SECONDS)

        threading.Thread(target=run, name="nfoforge-updates", daemon=True).start()

    def _look(self) -> Release | None:
        """The newer release, when a profile wants to know."""
        profiles = self._app.state.profiles
        for name in profiles.names():
            try:
                if profiles.load(name).settings.general.check_for_updates:
                    return self._app.state.updates.check()
            except (ProfileNotFound, ProfileUnavailable):
                continue
        return None

    def text(self) -> str:
        updates, found = self._app.state.updates, self.found
        if updates.installing:
            return "Installing the new version…"
        return f"Update to NfoForge {found.version}…" if found else ""

    def clicked(self) -> None:
        updates, found = self._app.state.updates, self.found
        if found is None or updates.installing:
            return
        if not updates.installable(found):
            webbrowser.open(found.url)
            return

        def ask() -> None:
            if not _message_box(
                UPDATE_TITLE,
                f"NfoForge {found.version} is out. Install it now?\n\nIt is "
                "downloaded first, which takes a minute or two. NfoForge then "
                "starts again by itself, once no release is being uploaded.",
                confirm=True,
            ):
                return
            updates.install(found.version)
            while updates.installing:
                time.sleep(0.5)
            if error := updates.progress.error:
                _message_box(UPDATE_TITLE, f"It was not installed.\n\n{error}")

        self._dialogs.show(UPDATE_TITLE, ask)


def run_tray(
    app: Any,
    server: uvicorn.Server,
    url: str,
    *,
    open_browser: bool = True,
    network_preference: Path | None = None,
    network_url: str | None = None,
) -> None:
    """Run `server` with an icon in the tray until either is stopped."""
    import pystray

    dialogs = _Dialogs()

    def open_page() -> None:
        webbrowser.open(url)

    def quit_app() -> None:
        if not app.state.runs.busy():
            server.should_exit = True
            return

        def ask() -> None:
            if _message_box(
                QUIT_TITLE,
                "A release is being uploaded. Quit anyway?\n\nIt may have reached "
                "some of its trackers. Its page asks which, the next time you "
                "start NfoForge.",
                confirm=True,
            ):
                server.should_exit = True

        dialogs.show(QUIT_TITLE, ask)

    items = [pystray.MenuItem("Open NfoForge", open_page, default=True)]
    if network_url and network_url != url:
        items.append(
            pystray.MenuItem(
                f"Open {network_url}", lambda: webbrowser.open(network_url)
            )
        )
    if network_preference is not None:
        items.append(
            pystray.MenuItem(
                lambda _item: (
                    "Disable network access…"
                    if network_preference.is_file()
                    else "Enable network access…"
                ),
                lambda: dialogs.show(
                    NETWORK_TITLE, lambda: toggle_network_access(network_preference)
                ),
            )
        )
    update = _UpdateItem(app, dialogs)
    items.append(
        pystray.MenuItem(
            lambda _item: update.text(),
            lambda: update.clicked(),
            visible=cast(Any, lambda _item: update.found is not None),
        )
    )
    items += [pystray.Menu.SEPARATOR, pystray.MenuItem("Quit", quit_app)]
    icon: Any = pystray.Icon("NfoForge", app_icon(), "NfoForge", pystray.Menu(*items))
    _steady_menu(icon)
    try:
        icon.run_detached()
        update.watch(icon)
    except Exception as error:  # some Linux desktops have no tray
        LOG.warning(LOG.LOG_SOURCE.BE, f"No tray icon ({error}); Ctrl+C stops it")
        icon = None
    if open_browser:
        threading.Timer(1.0, open_page).start()
    try:
        server.run()
    finally:
        if icon is not None:
            icon.stop()
