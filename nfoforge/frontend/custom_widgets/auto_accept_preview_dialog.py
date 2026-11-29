from collections import deque
from collections.abc import Sequence
from enum import Enum, auto
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer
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
"""The smallest a thumbnail is shown: the window opens at this size."""
MAX_THUMBNAIL_WIDTH = 960
"""The largest: thumbnails grow with the window up to this, and are decoded at
it, so a maximized window shows them sharp rather than stretched."""
_BUTTON_PADDING = 16
"""What a tool button adds around its icon, both sides together."""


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
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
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
        self._grid = grid = QGridLayout(grid_widget)
        # kept together in the middle of a wide window, not spread across it
        grid.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self._pending: deque[tuple[QToolButton, Path]] = deque()
        self._buttons: list[QToolButton] = []
        self._numbers: list[QLabel] = []
        for row, pair in enumerate(pairs):
            number = QLabel(f"{row + 1}.", grid_widget)
            number.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
            self._numbers.append(number)
            grid.addWidget(number, row, 0)
            for column, image in enumerate(pair, start=1):
                grid.addWidget(self._thumbnail(image, grid_widget), row, column)

        self._scroll = scroll = QScrollArea(self, widgetResizable=True)
        # always on: a scrollbar coming and going as the thumbnails resize
        # would change the width they are sized from, and resize them again
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        scroll.setWidget(grid_widget)
        scroll.viewport().installEventFilter(self)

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
        button.setIconSize(_icon_size(THUMBNAIL_WIDTH))
        button.clicked.connect(lambda _checked=False, path=image: self._enlarge(path))
        self._pending.append((button, image))
        self._buttons.append(button)
        return button

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self._scroll.viewport() and event.type() == QEvent.Type.Resize:
            self.fit_thumbnails(self._scroll.viewport().width())
        return super().eventFilter(watched, event)

    def fit_thumbnails(self, available: int) -> None:
        """Size the thumbnails so a pair fills `available` pixels across."""
        margins = self._grid.contentsMargins()
        spacing = max(self._grid.horizontalSpacing(), 0)
        number_width = max((n.sizeHint().width() for n in self._numbers), default=0)
        spare = (
            available
            - margins.left()
            - margins.right()
            - number_width
            - spacing * 2
            - _BUTTON_PADDING * 2
        )
        width = max(THUMBNAIL_WIDTH, min(MAX_THUMBNAIL_WIDTH, spare // 2))
        size = _icon_size(width)
        for button in self._buttons:
            button.setIconSize(size)

    def _load_next(self) -> None:
        if not self._pending:
            return
        button, image = self._pending.popleft()
        thumbnail = load_thumbnail(image, MAX_THUMBNAIL_WIDTH)
        button.setIcon(QIcon(QPixmap.fromImage(thumbnail)))
        QTimer.singleShot(0, self._load_next)

    def load_all_thumbnails(self) -> None:
        """Load the remaining thumbnails now, rather than one per event loop pass."""
        while self._pending:
            self._load_next()

    def _enlarge(self, image: Path) -> None:
        viewer = QDialog(self)
        viewer.setWindowTitle(image.name)
        viewer.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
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


def _icon_size(width: int) -> QSize:
    return QSize(width, width * 9 // 16)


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
