from collections.abc import Sequence
from functools import partial
import re
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QSize, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QCompleter,
    QDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from nfoforge.backend.rename_encode import RenameEncodeBackEnd
from nfoforge.backend.rename_files import RenamePlan, RenameResult
from nfoforge.backend.tokens import FileToken, Tokens, TokenSelection, TokenType
from nfoforge.backend.trackers.unit3d_ids import UNIT3D_DISTRIBUTORS
from nfoforge.backend.utils.filename_claims import (
    FilenameClaims,
    detect_filename_claims,
)
from nfoforge.backend.utils.rename_normalizations import (
    EDITION_INFO,
    FRAME_SIZE_INFO,
    LOCALIZATION_INFO,
    RE_RELEASE_INFO,
)
from nfoforge.backend.utils.streaming_services import (
    STREAMING_SERVICE_CHOICES,
)
from nfoforge.config.config import ConfigManager
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.core.disc import DISC_REGIONS, DiscType
from nfoforge.core.rename.choices import RenameChoices, quality_problem
from nfoforge.core.rename.movie import (
    commit_movie_rename,
    default_name_token,
    detect_movie_choices,
    disc_rename_plan,
    movie_name_problems,
    movie_rename_map,
    render_movie_name,
)
from nfoforge.enums.rename import QualitySelection
from nfoforge.frontend.custom_widgets.combo_box import CustomComboBox
from nfoforge.frontend.custom_widgets.rename_preview_dialog import RenamePreviewDialog
from nfoforge.frontend.custom_widgets.token_table import TokenTable
from nfoforge.frontend.global_signals import GSigs
from nfoforge.frontend.utils import build_h_line
from nfoforge.frontend.utils.qtawesome_theme_swapper import QTAThemeSwap
from nfoforge.frontend.utils.release_name_prompt import confirm_release_names
from nfoforge.frontend.utils.rename_operation import RenameOperationController
from nfoforge.frontend.wizards.wizard_base_page import BaseWizardPage
from nfoforge.packages.custom_types import RenameNormalization

if TYPE_CHECKING:
    from nfoforge.frontend.windows.main_window import MainWindow


class RenameEncode(BaseWizardPage):
    REPACK_REASONS = (
        "",
        "Repacked to correct filename",
        "Repacked due to subtitle issue",
        "Repacked to fix aspect ratio issue",
        "Repacked due to audio issues",
        "Repacked due to problem with file",
    )

    PROPER_REASONS = (
        "",
        "Proper for superior audio quality",
        "Proper for superior video quality",
        "Proper for superior video and audio quality",
    )

    REASON_STR = "Select or enter reason"

    def __init__(
        self, config: ConfigManager, context: ProcessingContext, parent: "MainWindow"
    ) -> None:
        super().__init__(config, context, parent)
        self.setTitle("Rename")
        self.setObjectName("renameEncode")
        self.setCommitPage(True)

        self.config = config
        self.context = context
        self.backend = RenameEncodeBackEnd(
            context.flat_filters,
            context.custom_edition_info,
            context.custom_cut_names,
        )
        self._input_ext: str | None = None
        self._token_window: QWidget | None = None
        self._overridden_tokens: set[str] = set()

        self._rename_operation = RenameOperationController(self)
        self._rename_operation.completed.connect(self._on_rename_completed)
        self._advance_after_rename = False

        self.media_label = QLabel()
        self.media_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum
        )
        self.media_label.setCursor(Qt.CursorShape.WhatsThisCursor)

        input_group_box = QGroupBox("Input")
        input_group_box.setSizePolicy(
            QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Maximum
        )
        input_group_box_layout = QVBoxLayout(input_group_box)
        input_group_box_layout.addWidget(self.media_label)

        options_group_box = QGroupBox("Options")
        options_group_box.setSizePolicy(
            QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Maximum
        )

        options_widget = QWidget(self)
        options_layout = QGridLayout(options_widget)
        options_layout.setColumnStretch(0, 1)
        options_layout.setColumnStretch(1, 1)
        options_layout.setColumnStretch(2, 1)
        options_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        edition_lbl = QLabel("Edition", self)
        self.edition_combo = CustomComboBox(
            completer=True,
            completer_strict=False,
            disable_mouse_wheel=True,
            parent=self,
        )
        self._update_combo_box(self.edition_combo, EDITION_INFO)
        self.edition_combo.currentIndexChanged.connect(self._update_edition_combo)
        edition_combo_line_edit = self.edition_combo.lineEdit()
        if not edition_combo_line_edit:
            raise AttributeError("Could not detect edition_combo.lineEdit()")
        edition_combo_line_edit.editingFinished.connect(self._update_edition_combo)

        self.frame_size_lbl = frame_size_lbl = QLabel("Frame Size", self)
        self.frame_size_combo = CustomComboBox(disable_mouse_wheel=True, parent=self)
        self._update_combo_box(self.frame_size_combo, FRAME_SIZE_INFO)
        self.frame_size_combo.currentIndexChanged.connect(self._update_frame_size_combo)

        self.localization_lbl = localization_lbl = QLabel("Localization", self)
        self.localization_combo = CustomComboBox(disable_mouse_wheel=True, parent=self)
        self._update_combo_box(self.localization_combo, LOCALIZATION_INFO)
        self.localization_combo.currentIndexChanged.connect(
            self._update_localization_combo
        )

        re_release_lbl = QLabel("Rerelease", self)
        self.re_release_combo = CustomComboBox(disable_mouse_wheel=True, parent=self)
        self._update_combo_box(self.re_release_combo, RE_RELEASE_INFO)
        self.re_release_combo.currentIndexChanged.connect(self._update_re_release_combo)

        self.repack_reason_lbl = QLabel("Repack Reason", self)
        self.repack_reason_combo = CustomComboBox(
            completer=True,
            completer_strict=False,
            disable_mouse_wheel=True,
            parent=self,
        )
        self.repack_reason_combo.setSizeAdjustPolicy(
            CustomComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.repack_reason_combo.addItems(self.REPACK_REASONS)
        repack_reason_combo_line_edit = self.repack_reason_combo.lineEdit()
        if not repack_reason_combo_line_edit:
            raise AttributeError("Could not detect repack_reason_combo.lineEdit()")
        repack_reason_combo_line_edit.setPlaceholderText(self.REASON_STR)
        self.repack_reason_lbl.hide()
        self.repack_reason_combo.hide()

        self.proper_reason_lbl = QLabel("Proper Reason", self)
        self.proper_reason_combo = CustomComboBox(
            completer=True,
            completer_strict=False,
            disable_mouse_wheel=True,
            parent=self,
        )
        self.proper_reason_combo.setSizeAdjustPolicy(
            CustomComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.proper_reason_combo.addItems(self.PROPER_REASONS)
        proper_reason_combo_line_edit = self.proper_reason_combo.lineEdit()
        if not proper_reason_combo_line_edit:
            raise AttributeError(
                "Could not detect proper_reason_combo_line_edit.lineEdit()"
            )
        proper_reason_combo_line_edit.setPlaceholderText(self.REASON_STR)
        self.proper_reason_lbl.hide()
        self.proper_reason_combo.hide()

        quality_combo_lbl = QLabel("Quality", self)
        self.quality_combo = CustomComboBox(
            completer=True,
            completer_strict=True,
            disable_mouse_wheel=True,
            parent=self,
        )
        self.quality_combo.addItem("")
        self.quality_combo.addItems([str(q) for q in QualitySelection])
        self.quality_combo.currentIndexChanged.connect(self._update_quality_combo)

        self.service_combo_lbl = service_combo_lbl = QLabel("Service", self)
        self.service_combo = CustomComboBox(
            completer=True,
            completer_strict=True,
            disable_mouse_wheel=True,
            parent=self,
        )
        self.service_combo.setToolTip(
            "Streaming service abbreviation, for web sources "
            "(Aither and LST require it)"
        )
        self.service_combo.addItem("")
        self.service_combo.addItems(STREAMING_SERVICE_CHOICES)
        self.service_combo.currentIndexChanged.connect(self._update_service_combo)

        self.remux_checkbox = QCheckBox("REMUX", self)
        self.remux_checkbox.setToolTip("Toggle REMUX token")
        self.remux_checkbox.toggled.connect(self._remux_toggle)

        self.hybrid_checkbox = QCheckBox("HYBRID", self)
        self.hybrid_checkbox.setToolTip("Toggle HYBRID token")
        self.hybrid_checkbox.toggled.connect(self._hybrid_toggle)

        checkboxes_layout = QHBoxLayout()
        checkboxes_layout.setContentsMargins(0, 0, 0, 0)
        checkboxes_layout.addWidget(self.remux_checkbox)
        checkboxes_layout.addWidget(self.hybrid_checkbox)

        # full disc only: shown in place of Frame Size and Localization, which
        # an untouched disc never has
        self.region_lbl = QLabel("Region", self)
        self.region_lbl.setToolTip(
            "Where the disc was released (USA, GBR, EUR...). Pre-filled when the "
            "folder name or disc label states it."
        )
        self.region_combo = CustomComboBox(
            completer=True,
            completer_strict=False,
            disable_mouse_wheel=True,
            parent=self,
        )
        self.region_combo.setToolTip(self.region_lbl.toolTip())
        self.region_combo.addItem("")
        self.region_combo.addItems(DISC_REGIONS)
        self.region_combo.currentTextChanged.connect(self._update_region)

        self.distributor_lbl = QLabel("Distributor", self)
        self.distributor_lbl.setToolTip(
            "Who released the disc (Criterion, Arrow...). Optional."
        )
        self.distributor_entry = QLineEdit(self)
        self.distributor_entry.setToolTip(self.distributor_lbl.toolTip())
        self.distributor_entry.setPlaceholderText("Optional")
        self.distributor_entry.textEdited.connect(self._update_distributor)
        # the names UNIT3D trackers know: a typed name off this list gets no id
        distributor_completer = QCompleter(
            sorted({name for _id, name in UNIT3D_DISTRIBUTORS}, key=str.casefold),
            self.distributor_entry,
        )
        distributor_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        distributor_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        distributor_completer.activated.connect(self._update_distributor)
        self.distributor_entry.setCompleter(distributor_completer)

        self._disc_widgets: tuple[QWidget, ...] = (
            self.region_lbl,
            self.region_combo,
            self.distributor_lbl,
            self.distributor_entry,
        )
        for widget in self._disc_widgets:
            widget.hide()

        release_group_lbl = QLabel("Release Group", self)
        release_group_lbl.setToolTip(
            "The group name on your output. Pre-filled from Settings > General, "
            "or from the input filename when release group parsing is on. "
            "Clearing it publishes this release with no group."
        )
        self.release_group_entry = QLineEdit(self)
        self.release_group_entry.setToolTip(release_group_lbl.toolTip())
        self.release_group_entry.setPlaceholderText("No group tag")
        self.release_group_entry.textEdited.connect(self.update_generated_name)

        self.token_override_lbl = token_override_lbl = QLabel(
            "Override File Name Tokens", self
        )
        view_tokens_popup_btn = QToolButton(self)
        QTAThemeSwap().register(
            view_tokens_popup_btn, "ph.eye-light", icon_size=QSize(20, 20)
        )
        view_tokens_popup_btn.setToolTip("Preview available file tokens")
        view_tokens_popup_btn.clicked.connect(self._see_tokens)
        token_override_layout = QHBoxLayout()
        token_override_layout.setContentsMargins(0, 0, 0, 0)
        token_override_layout.addWidget(token_override_lbl)
        token_override_layout.addWidget(
            view_tokens_popup_btn, alignment=Qt.AlignmentFlag.AlignRight
        )
        self.token_override = QLineEdit(self)
        self.token_override.textEdited.connect(self.update_generated_name)

        self.rename_token_control = RenameTokenControl(self)
        self.rename_token_control.row_modified.connect(self._update_override)

        self.override_group = QGroupBox(
            title="Override", parent=self, checkable=True, checked=False
        )
        self.override_group.toggled.connect(self._on_override_group_toggled)
        self.override_group.toggled.connect(self.update_generated_name)
        override_group_layout = QVBoxLayout(self.override_group)
        override_group_layout.addLayout(token_override_layout)
        override_group_layout.addWidget(self.token_override)
        override_group_layout.addWidget(self.rename_token_control)

        options_layout.addWidget(edition_lbl, 0, 0)
        options_layout.addWidget(self.edition_combo, 1, 0)
        options_layout.addWidget(frame_size_lbl, 0, 1)
        options_layout.addWidget(self.frame_size_combo, 1, 1)
        options_layout.addWidget(localization_lbl, 0, 2)
        options_layout.addWidget(self.localization_combo, 1, 2)
        # the same cells: a disc shows these, a file the two above
        options_layout.addWidget(self.region_lbl, 0, 1)
        options_layout.addWidget(self.region_combo, 1, 1)
        options_layout.addWidget(self.distributor_lbl, 0, 2)
        options_layout.addWidget(self.distributor_entry, 1, 2)
        options_layout.addWidget(re_release_lbl, 2, 0)
        options_layout.addWidget(self.re_release_combo, 3, 0)
        options_layout.addWidget(self.repack_reason_lbl, 2, 1)
        options_layout.addWidget(self.repack_reason_combo, 3, 1, 1, 2)
        options_layout.addWidget(self.proper_reason_lbl, 2, 1)
        options_layout.addWidget(self.proper_reason_combo, 3, 1, 1, 2)
        options_layout.addWidget(quality_combo_lbl, 4, 0)
        options_layout.addWidget(self.quality_combo, 5, 0)
        options_layout.addWidget(service_combo_lbl, 4, 1)
        options_layout.addWidget(self.service_combo, 5, 1)
        options_layout.addLayout(checkboxes_layout, 6, 0, 1, 1)
        options_layout.addWidget(build_h_line((6, 4, 6, 4)), 18, 0, 1, 3)
        options_layout.addWidget(release_group_lbl, 19, 0)
        options_layout.addWidget(self.release_group_entry, 20, 0, 1, 3)
        options_layout.addWidget(build_h_line((6, 4, 6, 4)), 21, 0, 1, 3)
        options_layout.addWidget(self.override_group, 22, 0, 1, 3)

        self.options_scroll_area = QScrollArea(self, widgetResizable=True)
        self.options_scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.options_scroll_area.setWidget(options_widget)

        group_box_layout = QVBoxLayout(options_group_box)
        group_box_layout.setContentsMargins(0, 0, 0, 0)
        group_box_layout.addWidget(self.options_scroll_area)

        self.output_group_box = output_group_box = QGroupBox("Output")
        output_group_box.setSizePolicy(
            QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Maximum
        )
        output_layout = QVBoxLayout(output_group_box)
        self.output_entry = QLineEdit()
        self.output_entry.setToolTip("Suggested name, updates automatically")
        self.output_entry.setReadOnly(True)

        # shown for a full disc, where the generated name may rename nothing
        self.disc_note = QLabel(self, wordWrap=True)
        self.disc_note.hide()

        # one run's answer, never saved: renaming stays on in the settings
        self.skip_rename_checkbox = QCheckBox(
            "Skip renaming for this run (keep current names)", self
        )
        self.skip_rename_checkbox.setToolTip(
            "Leave the files on disk as they are. The choices above still "
            "feed the release titles and the NFO."
        )

        output_layout.addWidget(self.output_entry)
        output_layout.addWidget(self.disc_note)
        output_layout.addWidget(self.skip_rename_checkbox)

        layout = QVBoxLayout(self)
        layout.addWidget(input_group_box)
        layout.addWidget(options_group_box)
        layout.addWidget(output_group_box)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

    def initializePage(self) -> None:
        # a movie is one file, index 0; a disc is named by its folder, not by
        # the clip standing in for it
        media_input = self.context.media_input
        release_name = media_input.release_name()
        self.media_label.setText(release_name)
        self.media_label.setToolTip(release_name)
        if media_input.is_disc():
            what = "image" if media_input.discs[0].is_image else "folder"
            self.disc_note.setText(
                f"Full disc: only the disc's {what} is renamed. Files inside a "
                "disc are never renamed."
                if self.config.settings.disc.rename_root_folder
                else "Full disc: nothing is renamed. The name above is only "
                "used for titles. Enable <b>Rename Disc Folder</b> in the movie "
                f"settings to rename the disc's {what} to it."
            )
        self.disc_note.setVisible(media_input.is_disc())
        self._set_disc_mode(media_input.is_disc())
        self.skip_rename_checkbox.setChecked(False)
        # a disc left alone by the settings has nothing to skip
        self.skip_rename_checkbox.setVisible(
            not media_input.is_disc() or self.config.settings.disc.rename_root_folder
        )

        choices = detect_movie_choices(self.context, self.config.settings)
        for combo, value in (
            (self.edition_combo, choices.edition),
            (self.frame_size_combo, choices.frame_size),
            (self.localization_combo, choices.localization),
            (self.re_release_combo, choices.re_release),
            (self.service_combo, choices.streaming_service),
        ):
            idx = combo.findText(value)
            combo.setCurrentIndex(idx if idx > -1 else 0)
        self.remux_checkbox.setChecked(choices.remux)
        self.hybrid_checkbox.setChecked(choices.hybrid)

        self.token_override.setText(self._default_token())
        if media_input.is_disc():
            self.region_combo.setCurrentText(choices.region)
            self.distributor_entry.setText(choices.distributor)
            self._update_region(choices.region)
            self._update_distributor(choices.distributor)

        if choices.quality:
            quality_idx = self.quality_combo.findText(str(choices.quality))
            if quality_idx > -1:
                self.quality_combo.setCurrentIndex(quality_idx)

        self.release_group_entry.setText(choices.release_group)

        self.update_generated_name()

    def validatePage(self) -> bool:
        if self._advance_after_rename:
            self._advance_after_rename = False
            return self._complete_validation()
        if self._rename_operation.is_running:
            return False

        media_input = self.context.media_input
        if self.skip_rename_checkbox.isChecked():
            # nothing moves, so the names that go out are the current ones
            if not self._quality_validations() or not confirm_release_names(
                self, self.config, self.context, [media_input.release_name()]
            ):
                return False
            return self._complete_validation()

        if not self._name_validations() or not self._quality_validations():
            return False
        output_name = self.output_entry.text().strip()
        if not confirm_release_names(self, self.config, self.context, [output_name]):
            return False
        plan: RenamePlan | None
        try:
            if media_input.is_disc():
                # only the disc's folder or image, and only when asked for
                plan = (
                    disc_rename_plan(media_input, output_name)
                    if self.config.settings.disc.rename_root_folder
                    else None
                )
            else:
                renames = movie_rename_map(media_input, output_name)
                plan = (
                    RenamePlan.build(renames, media_input.input_path)
                    if renames
                    else None
                )
        except ValueError as error:
            QMessageBox.warning(self, "Invalid Rename", str(error))
            return False
        # If there are no actual renames, skip the preview and worker.
        if plan is None:
            return self._complete_validation()

        preview_dialog = RenamePreviewDialog(self)
        preview_dialog.set_renames(
            plan.file_targets,
            (plan.directory_targets or None) if media_input.is_disc() else None,
        )
        if preview_dialog.exec() != QDialog.DialogCode.Accepted:
            return False

        # a mounted image cannot be renamed; it is mounted again on completion
        media_input.unmount_disc_images()
        self._rename_operation.start(plan, "Renaming media...")
        return False

    @Slot(object)
    def _on_rename_completed(self, result: object) -> None:
        if not isinstance(result, RenameResult):
            QMessageBox.critical(
                self, "Rename Failed", "The rename operation returned invalid data."
            )
            return

        current_input = self.context.media_input.input_path
        if result.path_mapping or result.updated_input_path != current_input:
            self.context.media_input.apply_rename_mapping(
                result.path_mapping,
                result.updated_input_path,
            )

        if not result.success:
            message = result.message or "The rename operation failed."
            if result.rollback_complete:
                QMessageBox.warning(self, "Rename Failed", message)
            else:
                QMessageBox.critical(self, "Rename Requires Attention", message)
            return

        try:
            self.context.media_input.require_existing_media_paths(
                include_comparison=True
            )
        except (FileNotFoundError, RuntimeError) as error:
            QMessageBox.critical(
                self,
                "Rename Verification Failed",
                f"The files were renamed, but the updated media paths could not "
                f"be verified:\n\n{error}",
            )
            return

        self._advance_after_rename = True
        GSigs().wizard_next.emit()

    def _complete_validation(self) -> bool:
        try:
            self.context.media_input.require_existing_media_paths(
                include_comparison=True
            )
        except (FileNotFoundError, RuntimeError) as error:
            QMessageBox.warning(self, "Media Files Unavailable", str(error))
            return False

        commit_movie_rename(
            self.context,
            RenameChoices(
                edition=self.edition_combo.currentText(),
                frame_size=self.frame_size_combo.currentText(),
                repack_reason=self.repack_reason_combo.currentText(),
                proper_reason=self.proper_reason_combo.currentText(),
            ),
            self.backend.override_tokens,
            self.output_entry.text(),
        )
        self._close_token_window()
        super().validatePage()
        return True

    def _detected_claims(self) -> FilenameClaims:
        """The film's claims -- the film's alone.

        `file_list` is not one file. The input page has no media type to
        branch on (it is not set until the next page), so a folder input
        keeps every video that is not a sample, and a film shipped with an
        `Extras` folder arrives as several paths. Reading the whole list
        here applied the pack-agreement rule to bloopers, which then
        outvoted the film: switching Quality to a disc source cleared the
        REMUX tick the film had earned.

        Index 0 is the film, the same assumption `initializePage` states
        and pre-fills from, so the two now answer alike.
        """
        return detect_filename_claims(
            # the folder name for a disc: its clip is called `00001`
            [self.context.media_input.release_name()],
            self.config.settings.movie.claims,
            self.context.custom_edition_info,
        )

    def _auto_check_remux_checkbox(self) -> None:
        """Re-apply the detected REMUX claim.

        Called when the quality combo moves to a disc source, which
        re-enables the checkbox after a non-disc quality forced it off.
        Goes through the same detector as the initial pre-fill, so a
        switched-off REMUX category stays off.
        """
        self.remux_checkbox.setChecked(bool(self._detected_claims().remux))

    @Slot(bool)
    def _on_override_group_toggled(self, checked: bool) -> None:
        if not checked:
            # remove only the overridden tokens
            for k in self._overridden_tokens:
                self.backend.override_tokens.pop(k, None)
                self.context.shared_data.dynamic_data.get("override_tokens", {}).pop(
                    k, None
                )
            self._overridden_tokens.clear()
            self.update_generated_name()

    @Slot(tuple)
    def _update_override(self, data: tuple[str, str]) -> None:
        self.backend.override_tokens[data[0]] = data[1]
        self._overridden_tokens.add(data[0])
        if data[0] == "release_group":
            self.release_group_entry.setText(data[1].lstrip("-"))
        self.update_generated_name()

    @Slot()
    def _see_tokens(self) -> None:
        if self._token_window:
            return

        self._token_window = QDialog(
            parent=self, f=Qt.WindowType.Window, sizeGripEnabled=True, modal=False
        )
        self._token_window.setWindowTitle("Tokens")
        self._token_window.setWindowFlag(Qt.WindowType.WindowMinimizeButtonHint, False)
        self._token_window.resize(self.geometry().size())
        self._token_window.finished.connect(self._close_token_window)

        user_tokens = [
            TokenType(f"{{{k}}}", "User Token")
            for k, (_, t) in self.config.settings.user_tokens.tokens.items()
            if TokenSelection(t) is TokenSelection.FILE_TOKEN
        ]

        token_widget = TokenTable(
            tokens=sorted(Tokens().get_token_objects(FileToken)) + user_tokens,
            remove_brackets=False,
            parent=self._token_window,
        )

        layout = QVBoxLayout()
        layout.addWidget(token_widget)
        self._token_window.setLayout(layout)
        self._token_window.show()

    @Slot(int)
    def _close_token_window(self, _: int | None = None) -> None:
        if self._token_window:
            self._token_window.deleteLater()
        self._token_window = None

    def _name_validations(self) -> bool:
        output_name = self.output_entry.text().strip()
        if output_name and self._input_ext is None:
            QMessageBox.warning(
                self,
                "Invalid Rename",
                "A valid filename could not be generated from the selected media.",
            )
            return False
        problems = movie_name_problems(
            output_name, self.context.media_input.file_list[0]
        )
        if problems:
            QMessageBox.warning(self, "Invalid Rename", problems[0])
            return False
        return True

    def _quality_validations(self) -> bool:
        text = self.quality_combo.currentText()
        problem = quality_problem(
            QualitySelection(text) if text else None, self.context.media_input
        )
        if problem:
            QMessageBox.warning(self, "Error", problem)
            return False
        return True

    def _default_token(self) -> str:
        return default_name_token(self.config.settings, self.context.media_input)

    def _set_disc_mode(self, is_disc: bool) -> None:
        """Show what can describe a full disc, and hide what cannot.

        An untouched disc has no frame size, localization, streaming service,
        REMUX or HYBRID claim to make; it has a region and a distributor.
        """
        for widget in (
            self.frame_size_lbl,
            self.frame_size_combo,
            self.localization_lbl,
            self.localization_combo,
            self.service_combo_lbl,
            self.service_combo,
            self.remux_checkbox,
            self.hybrid_checkbox,
        ):
            widget.setHidden(is_disc)
        for widget in self._disc_widgets:
            widget.setVisible(is_disc)
        if not is_disc:
            for name in ("region", "distributor"):
                self.backend.override_tokens.pop(name, None)
            self.output_group_box.setTitle("Output")
            self.token_override_lbl.setText("Override File Name Tokens")
            return
        disc_type = self.context.media_input.discs[0].disc_type
        kind = "DVD" if disc_type is DiscType.DVD else "Blu-ray"
        self.output_group_box.setTitle(f"{kind} Disc Name")
        self.token_override_lbl.setText(f"Override {kind} Disc Name Tokens")

    @Slot(str)
    def _update_region(self, text: str) -> None:
        # written even when blank: clearing a detected region is the user
        # saying the release has none, which has to beat the detection
        self.backend.override_tokens["region"] = text.strip().upper()
        self.update_generated_name()

    @Slot(str)
    def _update_distributor(self, text: str) -> None:
        self._update_override_tokens("distributor", text.strip())

    @Slot(int)
    def _update_edition_combo(self, _: int | None = None) -> None:
        self._update_override_tokens(
            "edition", self.edition_combo.currentText().strip()
        )

    @Slot(int)
    def _update_frame_size_combo(self, _: int) -> None:
        self._update_override_tokens("frame_size", self.frame_size_combo.currentText())

    @Slot(int)
    def _update_localization_combo(self, _: int) -> None:
        self._update_override_tokens(
            "localization", self.localization_combo.currentText()
        )

    @Slot(int)
    def _update_quality_combo(self, _: int) -> None:
        cur_text = self.quality_combo.currentText()

        # if not using dvd or bluray disable REMUX
        if cur_text:
            if QualitySelection(cur_text) not in {
                QualitySelection.DVD,
                QualitySelection.BLURAY,
                QualitySelection.UHD_BLURAY,
            }:
                self.remux_checkbox.setChecked(False)
                self.remux_checkbox.setEnabled(False)
            else:
                self.remux_checkbox.setEnabled(True)
                self._auto_check_remux_checkbox()

        self._sync_service_combo_to_quality(cur_text)

        # update override
        self._update_override_tokens("source", cur_text, False if cur_text else True)

    def _sync_service_combo_to_quality(self, quality_text: str) -> None:
        """Only a web source can carry a streaming service.

        The same rule the token applies, surfaced in the UI: switching a
        release to BluRay clears and disables Service rather than leaving a
        stale "AMZN" selected next to a disc source.
        """
        if not quality_text:
            self.service_combo.setEnabled(True)
            return

        is_web = QualitySelection(quality_text) in {
            QualitySelection.WEB_DL,
            QualitySelection.WEB_RIP,
        }
        if not is_web:
            self.service_combo.setCurrentIndex(0)
        self.service_combo.setEnabled(is_web)

    @Slot(int)
    def _update_service_combo(self, _: int) -> None:
        self._update_override_tokens(
            "streaming_service", self.service_combo.currentText()
        )

    @Slot(int)
    def _update_re_release_combo(self, _: int) -> None:
        self._update_override_tokens("re_release", self.re_release_combo.currentText())
        self._enable_re_release_widgets(self.re_release_combo)

    @Slot(bool)
    def _remux_toggle(self, e: bool) -> None:
        self._update_override_tokens("remux", "REMUX", remove=not e)

    @Slot(bool)
    def _hybrid_toggle(self, e: bool) -> None:
        self._update_override_tokens("hybrid", "HYBRID", remove=not e)

    def _update_override_tokens(self, k: str, v: str, remove: bool = False) -> None:
        if remove or not v:
            self.backend.override_tokens.pop(k, None)
        else:
            self.backend.override_tokens[k] = v
        self.update_generated_name()

    @Slot(int)
    def update_generated_name(self, _: int | None = None) -> None:
        """Update the generated name based on current selections."""

        token = self._default_token()
        if self.override_group.isChecked():
            token = self.token_override.text()
        else:
            self.token_override.setText(token)

        # This page is stage 2, so the field is the whole answer: written
        # unconditionally, including blank. A blank here is the user deciding
        # this release carries no group, which has to beat the configured tag
        # rather than fall through to it.
        self.backend.override_tokens["release_group"] = (
            self.release_group_entry.text().strip()
        )

        get_file_name = render_movie_name(
            self.context, self.config.settings, self.backend, token
        )

        if get_file_name and self.backend.token_replacer:
            # update rename token control
            sort_token_order = re.findall(
                r"\{(?:[:][^:}]+:)*([a-z_]+)(?:[:][^:}]+:)*\}", token
            )
            sort_token_data = self.backend.token_replacer.token_data.get_dict()  # pyright: ignore[reportAttributeAccessIssue]
            sorted_token_data = {
                k: sort_token_data[k]
                for k in sort_token_order
                if k in sort_token_data and sort_token_data[k]
            }
            self.rename_token_control.populate_table(sorted_token_data)

            # update entries
            self._input_ext = get_file_name.suffix
            self.output_entry.setText(str(get_file_name.with_suffix("")))
        else:
            self._input_ext = None
            self.output_entry.clear()

    def _reset_re_release_reason_widgets(self) -> None:
        """Hide and reset both repack and proper reason widgets."""
        for lbl, combo in [
            (self.repack_reason_lbl, self.repack_reason_combo),
            (self.proper_reason_lbl, self.proper_reason_combo),
        ]:
            lbl.hide()
            combo.hide()
            combo.setCurrentIndex(0)
            line_edit = combo.lineEdit()
            if line_edit:
                line_edit.setPlaceholderText(self.REASON_STR)

    def _enable_re_release_widgets(self, combo: CustomComboBox) -> None:
        """Show the appropriate reason widgets based on rerelease combo selection."""
        self._reset_re_release_reason_widgets()

        if combo is self.re_release_combo:
            text = combo.currentText().lower()
            if "repack" in text:
                self.repack_reason_lbl.show()
                self.repack_reason_combo.show()
            elif "proper" in text:
                self.proper_reason_lbl.show()
                self.proper_reason_combo.show()

    @staticmethod
    def _update_combo_box(
        combobox: CustomComboBox,
        items: Sequence[RenameNormalization],
    ) -> None:
        combobox.addItem("")
        for item in items:
            combobox.addItem(item.normalized)


class RenameTokenControl(QWidget):
    row_modified = Signal(tuple)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        desc = QLabel(
            """\
            <br>
            <span style="font-style: italic; font-size: smaller;"><strong>Note:</strong> Modifying the tokens 
            below will only update corresponding <strong>title</strong> tokens (global/per tracker) if they share 
            the same token.</span>""",
            self,
            wordWrap=True,
        )

        self.search_bar = QLineEdit(self)
        self.search_bar.setPlaceholderText("Search...")
        self.search_bar.textChanged.connect(self.filter_table)

        self.table = QTableWidget(self)
        self.table.setColumnCount(2)
        self.table.setMinimumHeight(180)
        self.table.setHorizontalHeaderLabels(("Token", "Value (click to edit)"))
        self.table.setFrameShape(QFrame.Shape.Box)
        self.table.setFrameShadow(QFrame.Shadow.Sunken)
        self.table.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.table.itemChanged.connect(self._item_changed)

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.addWidget(desc)
        self.main_layout.addWidget(self.search_bar)
        self.main_layout.addWidget(self.table)

    def populate_table(self, tokens: dict[str, Any]) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.clearContents()
        self.table.setRowCount(len(tokens))

        for idx, (token, value) in enumerate(tokens.items()):
            # build token item
            token_item = QTableWidgetItem(f"{{{token}}}")
            token_item.setFlags(
                token_item.flags()
                & ~Qt.ItemFlag.ItemIsEditable
                & ~Qt.ItemFlag.ItemIsSelectable
            )
            self.table.setItem(idx, 0, token_item)

            # build editable item
            item = QTableWidgetItem(value)
            item.setFlags(
                item.flags()
                | Qt.ItemFlag.ItemIsEditable
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsEnabled
            )
            self.table.setItem(idx, 1, item)

        self.setup_table_properties()
        self.table.blockSignals(False)

    def setup_table_properties(self) -> None:
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setAutoScroll(False)

    @Slot(QTableWidgetItem)
    def _item_changed(self, item: QTableWidgetItem) -> None:
        token = self.table.item(item.row(), 0)
        if token and item:
            QTimer.singleShot(
                1,
                partial(
                    self.row_modified.emit, (token.text().strip("{}"), item.text())
                ),
            )

    def get_token_values(self) -> dict[str, str]:
        """Return a dict of token: value"""
        values: dict[str, str] = {}
        for row in range(self.table.rowCount()):
            token = self.table.item(row, 0)
            value = self.table.item(row, 1)
            if token is not None and value is not None:
                values[token.text()] = value.text()
        return values

    @Slot(str)
    def filter_table(self, text: str) -> None:
        for row in range(self.table.rowCount()):
            match = False
            for column in range(self.table.columnCount()):
                item = self.table.item(row, column)
                if item and text.lower() in item.text().lower():
                    match = True
                    break
            self.table.setRowHidden(row, not match)
