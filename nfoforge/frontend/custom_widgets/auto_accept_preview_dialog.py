from collections import deque
from collections.abc import Sequence
from enum import Enum, auto
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QImage, QImageReader, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from nfoforge.core.screenshots.plan import comparison_pairs
from nfoforge.frontend.custom_widgets.image_label import ImageLabel

THUMBNAIL_WIDTH = 360


class AutoAcceptChoice(Enum):
    USE = auto()
    """Use the images as they are."""
    REVIEW = auto()
    """Regenerate with the viewer, to pick the images by hand."""
    NONE = auto()
    """The window was closed: the images are not used."""


class AutoAcceptPreviewDialog(QDialog):
    """A last look at an auto-accepted comparison before it is used.

    Auto-accept picks the frames without looking at what is in them, so a
    person still sees them here. Nothing can be changed: the images are used
    as they are, or the run is regenerated with the viewer. Closing the window
    answers neither, so a stray click never accepts the images.
    """

    def __init__(self, images: Sequence[Path], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("autoAcceptPreviewDialog")
        self.setWindowTitle("Check the comparison")
        self.choice = AutoAcceptChoice.NONE

        pairs = comparison_pairs(images)
        info_lbl = QLabel(
            f'<h3 style="margin: 0; margin-bottom: 6px;">Sync confirmed: '
            f"{len(pairs)} pair(s) picked</h3>"
            "<span>These frames were picked without anyone looking at them. "
            "Check them before they are used. Click an image to see it full "
            "size.</span>",
            wordWrap=True,
            parent=self,
        )

        grid_widget = QWidget(self)
        grid = QGridLayout(grid_widget)
        self._pending: deque[tuple[QToolButton, Path]] = deque()
        for row, pair in enumerate(pairs):
            number = QLabel(f"{row + 1}.", grid_widget)
            number.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
            grid.addWidget(number, row, 0)
            for column, image in enumerate(pair, start=1):
                grid.addWidget(self._thumbnail(image, grid_widget), row, column)

        scroll = QScrollArea(self, widgetResizable=True)
        scroll.setWidget(grid_widget)

        button_box = QDialogButtonBox(self)
        self.use_btn = button_box.addButton(
            "Use these images", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.review_btn = button_box.addButton(
            "Regenerate and pick", QDialogButtonBox.ButtonRole.ActionRole
        )
        self.review_btn.setToolTip(
            "Generate the full set of candidates again and open the viewer, "
            "to choose the images yourself."
        )
        self.use_btn.clicked.connect(self._on_use)
        self.review_btn.clicked.connect(self._on_review)
        if isinstance(self.use_btn, QPushButton):
            self.use_btn.setDefault(True)

        layout = QVBoxLayout(self)
        layout.addWidget(info_lbl)
        layout.addWidget(scroll, stretch=1)
        layout.addWidget(button_box)
        self.resize(THUMBNAIL_WIDTH * 2 + 120, 720)

        # Thumbnails load one per event loop pass: decoding a few dozen 4K
        # PNGs up front would leave the window blank until all were done.
        QTimer.singleShot(0, self._load_next)

    def _thumbnail(self, image: Path, parent: QWidget) -> QToolButton:
        button = QToolButton(parent)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        button.setAutoRaise(True)
        button.setText(image.stem)
        button.setToolTip(str(image))
        button.setIconSize(QSize(THUMBNAIL_WIDTH, THUMBNAIL_WIDTH * 9 // 16))
        button.clicked.connect(lambda _checked=False, path=image: self._enlarge(path))
        self._pending.append((button, image))
        return button

    def _load_next(self) -> None:
        if not self._pending:
            return
        button, image = self._pending.popleft()
        button.setIcon(QIcon(QPixmap.fromImage(load_thumbnail(image))))
        QTimer.singleShot(0, self._load_next)

    def load_all_thumbnails(self) -> None:
        """Load the remaining thumbnails now, rather than one per event loop pass."""
        while self._pending:
            self._load_next()

    def _enlarge(self, image: Path) -> None:
        viewer = QDialog(self)
        viewer.setWindowTitle(image.name)
        label = ImageLabel(viewer)
        label.setImage(QImage(str(image)))
        layout = QVBoxLayout(viewer)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label)
        screen = self.screen().availableGeometry()
        viewer.resize(screen.width() * 4 // 5, screen.height() * 4 // 5)
        viewer.exec()
        viewer.deleteLater()

    def _on_use(self) -> None:
        self.choice = AutoAcceptChoice.USE
        self.accept()

    def _on_review(self) -> None:
        self.choice = AutoAcceptChoice.REVIEW
        self.accept()


def load_thumbnail(image: Path, width: int = THUMBNAIL_WIDTH) -> QImage:
    """`image` scaled to `width`, keeping its shape. An unreadable file gives a
    null image, which shows as an empty button rather than an error."""
    reader = QImageReader(str(image))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and size.width() > width:
        reader.setScaledSize(
            size.scaled(width, size.height(), Qt.AspectRatioMode.KeepAspectRatio)
        )
    return reader.read()
