"""Coverage for the last look at an auto-accepted comparison.

What its buttons hand back is the whole of its contract: closing the window
must never count as accepting the images.
"""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QDialog, QToolButton
import pytest

from nfoforge.frontend.custom_widgets.auto_accept_preview_dialog import (
    MAX_THUMBNAIL_WIDTH,
    THUMBNAIL_WIDTH,
    AutoAcceptChoice,
    AutoAcceptPreviewDialog,
    load_thumbnail,
)


def _png(path: Path, width: int = 1920, height: int = 1080) -> Path:
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor("gray"))
    assert image.save(str(path))
    return path


def _pairs(tmp_path: Path, count: int = 2) -> list[Path]:
    return [
        _png(tmp_path / f"{number:02d}{side}_{name}__{number * 100}.png")
        for number in range(1, count + 1)
        for side, name in (("a", "source"), ("b", "encode"))
    ]


def test_closing_the_dialog_untouched_uses_nothing(tmp_path: Path) -> None:
    dialog = AutoAcceptPreviewDialog(_pairs(tmp_path))

    dialog.reject()  # what the titlebar's close and Esc do

    assert dialog.choice is AutoAcceptChoice.NONE


def test_use_these_images(tmp_path: Path) -> None:
    dialog = AutoAcceptPreviewDialog(_pairs(tmp_path))

    dialog.use_btn.click()

    assert dialog.choice is AutoAcceptChoice.USE


def test_regenerate_and_pick(tmp_path: Path) -> None:
    dialog = AutoAcceptPreviewDialog(_pairs(tmp_path))

    dialog.review_btn.click()

    assert dialog.choice is AutoAcceptChoice.REVIEW


def test_every_image_is_shown_and_loaded(tmp_path: Path) -> None:
    images = _pairs(tmp_path, count=3)
    dialog = AutoAcceptPreviewDialog(images)

    dialog.load_all_thumbnails()

    buttons = dialog.findChildren(QToolButton)
    assert sorted(button.toolTip() for button in buttons) == sorted(map(str, images))
    assert all(not button.icon().isNull() for button in buttons)


def test_thumbnails_are_scaled_down_keeping_their_shape(tmp_path: Path) -> None:
    thumbnail = load_thumbnail(_png(tmp_path / "01a_source.png", 3840, 1600))

    assert thumbnail.width() == THUMBNAIL_WIDTH
    assert thumbnail.height() == 1600 * THUMBNAIL_WIDTH // 3840


def test_an_unreadable_image_gives_an_empty_thumbnail(tmp_path: Path) -> None:
    broken = tmp_path / "01a_source.png"
    broken.write_bytes(b"not a png")

    assert load_thumbnail(broken).isNull()


def test_the_dialog_can_be_maximized(tmp_path: Path) -> None:
    dialog = AutoAcceptPreviewDialog(_pairs(tmp_path))

    assert dialog.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint


def test_the_full_size_view_can_be_maximized(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    images = _pairs(tmp_path)
    dialog = AutoAcceptPreviewDialog(images)
    flags: list[Qt.WindowType] = []
    monkeypatch.setattr(
        QDialog, "exec", lambda viewer: flags.append(viewer.windowFlags()) or 0
    )

    dialog._enlarge(images[0])

    assert len(flags) == 1
    assert flags[0] & Qt.WindowType.WindowMaximizeButtonHint


def _icon_widths(dialog: AutoAcceptPreviewDialog) -> set[int]:
    return {button.iconSize().width() for button in dialog.findChildren(QToolButton)}


def test_thumbnails_grow_with_the_window_up_to_a_limit(tmp_path: Path) -> None:
    dialog = AutoAcceptPreviewDialog(_pairs(tmp_path))
    assert _icon_widths(dialog) == {THUMBNAIL_WIDTH}

    dialog.fit_thumbnails(1600)
    (grown,) = _icon_widths(dialog)
    assert THUMBNAIL_WIDTH < grown < MAX_THUMBNAIL_WIDTH

    dialog.fit_thumbnails(10_000)
    assert _icon_widths(dialog) == {MAX_THUMBNAIL_WIDTH}

    dialog.fit_thumbnails(200)
    assert _icon_widths(dialog) == {THUMBNAIL_WIDTH}


def test_thumbnails_are_decoded_large_enough_to_grow_into(tmp_path: Path) -> None:
    dialog = AutoAcceptPreviewDialog(_pairs(tmp_path))

    dialog.load_all_thumbnails()

    sizes = {
        button.icon().availableSizes()[0].width()
        for button in dialog.findChildren(QToolButton)
    }
    assert sizes == {MAX_THUMBNAIL_WIDTH}
