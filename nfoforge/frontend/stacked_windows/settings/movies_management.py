from collections.abc import Sequence
from typing import TYPE_CHECKING, cast

from PySide6.QtCore import QSize, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from nfoforge.backend.token_replacer import TokenReplacer
from nfoforge.backend.tokens import FileToken, Tokens, TokenSelection, TokenType
from nfoforge.backend.utils.example_parsed_movie_data import (
    EXAMPLE_FILE_NAME,
    EXAMPLE_MEDIA_INPUT_PAYLOAD,
    EXAMPLE_MEDIAINFO_OUTPUT_STR,
    EXAMPLE_SEARCH_PAYLOAD,
)
from nfoforge.backend.utils.filename_claims import (
    FilenameClaims,
    detect_filename_claims,
)
from nfoforge.config.config import ConfigManager
from nfoforge.config.models import (
    DynamicRangeSettings,
    DynamicRangeSettingsData,
)
from nfoforge.enums.token_replacer import (
    FILENAME_COLON_OPTIONS,
    ColonReplace,
    UnfilledTokenRemoval,
)
from nfoforge.frontend.custom_widgets.basic_code_editor import CodeEditor
from nfoforge.frontend.custom_widgets.combo_box import CustomComboBox
from nfoforge.frontend.custom_widgets.token_table import TokenTable
from nfoforge.frontend.global_signals import GSigs
from nfoforge.frontend.stacked_windows.settings.base import BaseSettings
from nfoforge.frontend.utils import build_h_line, set_top_parent_geometry
from nfoforge.frontend.utils.qtawesome_theme_swapper import QTAThemeSwap

if TYPE_CHECKING:
    from nfoforge.frontend.stacked_windows.settings.settings import Settings
    from nfoforge.frontend.windows.main_window import MainWindow


class MoviesManagementSettings(BaseSettings):
    """Movie specific settings"""

    def __init__(
        self, config: ConfigManager, main_window: "MainWindow", parent: "Settings"
    ) -> None:
        super().__init__(config=config, main_window=main_window, parent=parent)
        self.setObjectName("movieManagementSettings")

        # hook up signals
        self.load_saved_settings.connect(self._load_saved_settings)
        self.update_saved_settings.connect(self._save_settings)
        GSigs().token_state_changed.connect(self._token_state_changed)
        GSigs().global_management_state_changed.connect(
            self._global_management_state_changed
        )

        # live state cache for real-time updates
        self._live_title_clean_rules: list[tuple[str, str]] | None = None
        self._live_video_dynamic_range: DynamicRangeSettings | None = None

        # controls
        # rename
        self.rename_check_box = QCheckBox("Rename Movies", self)
        self.rename_check_box.setToolTip(
            "Will use the existing file name if renaming is disabled"
        )

        preview_example_data_btn = QToolButton(self)
        QTAThemeSwap().register(
            preview_example_data_btn, "ph.eye-light", icon_size=QSize(20, 20)
        )
        preview_example_data_btn.setToolTip("Preview example filename and MediaInfo")
        preview_example_data_btn.clicked.connect(self._show_example_input_data)

        control_top_layout = QHBoxLayout()
        control_top_layout.setContentsMargins(0, 0, 0, 0)
        control_top_layout.addWidget(self.rename_check_box)
        control_top_layout.addStretch()
        control_top_layout.addWidget(preview_example_data_btn)

        # layout
        self.controls_box = QGroupBox("Controls")
        self.controls_layout = QVBoxLayout(self.controls_box)
        self.controls_layout.addLayout(control_top_layout)

        # claims read out of the input filename. These live in Controls
        # rather than the Filename box because claims feed titles too.
        self.claims_master = self._build_claims_master(self)
        self.claims_master.toggled.connect(self._on_claims_master_toggled)
        self.claims_master.clicked.connect(self._update_file_token_example)
        self.claim_checks = self._build_claim_checks(self)
        for claim_check in self.claim_checks.values():
            claim_check.clicked.connect(self._update_file_token_example)
        self.controls_layout.addWidget(self.claims_master)
        self.controls_layout.addLayout(
            self._build_claim_checks_layout(self.claim_checks)
        )

        # colon replace for file name. Also in Controls, for symmetry with
        # the Series tab, where it cannot sit inside the Filename box: that
        # box is per-format and colon handling is shared across all three.
        fn_colon_replace_lbl, self.fn_colon_replace = self._build_colon_replace_combo(
            """<span><span style="font-weight: bold;">Filename</span> Colon Replacement</span>""",
            self,
            FILENAME_COLON_OPTIONS,
        )
        self.fn_colon_replace.currentIndexChanged.connect(
            self._update_file_token_example
        )
        fn_colon_layout = QHBoxLayout()
        fn_colon_layout.setContentsMargins(0, 0, 0, 0)
        fn_colon_layout.addWidget(fn_colon_replace_lbl)
        fn_colon_layout.addWidget(self.fn_colon_replace)
        fn_colon_layout.addStretch()
        self.controls_layout.addLayout(fn_colon_layout)

        # full discs: only the root folder can be renamed, and only on request
        self.rename_disc_folder_check_box = QCheckBox("Rename Disc Folder", self)
        self.rename_disc_folder_check_box.setToolTip(
            "Rename a full disc's (Blu-ray / DVD) root folder, or its .iso "
            "image, to the generated name. Files inside a disc are never renamed."
        )
        self.controls_layout.addWidget(self.rename_disc_folder_check_box)

        # a disc is named as the medium, with its own templates
        self.bluray_name_token_input = QLineEdit(self)
        self.bluray_name_token_input.setToolTip(
            "How a full Blu-ray is named, e.g. "
            "Movie 2020 1080p GBR Blu-ray AVC DTS-HD MA 5.1-Group"
        )
        self.dvd_name_token_input = QLineEdit(self)
        self.dvd_name_token_input.setToolTip(
            "How a full DVD is named, e.g. Movie 2020 PAL DVD9 AC3 5.1-Group"
        )
        disc_tokens_layout = QGridLayout()
        disc_tokens_layout.setContentsMargins(0, 0, 0, 0)
        disc_tokens_layout.addWidget(QLabel("Blu-ray Disc Name Tokens", self), 0, 0)
        disc_tokens_layout.addWidget(self.bluray_name_token_input, 0, 1)
        disc_tokens_layout.addWidget(QLabel("DVD Disc Name Tokens", self), 1, 0)
        disc_tokens_layout.addWidget(self.dvd_name_token_input, 1, 1)
        disc_tokens_layout.setColumnStretch(1, 1)
        self.controls_layout.addLayout(disc_tokens_layout)

        # format file name
        format_file_name_lbl = QLabel("Token", self)
        format_file_name_lbl.setToolTip(
            "Select which tokens are used to generate the renamed file name"
        )
        self.format_file_name_token_input = QLineEdit(self)
        self.format_file_name_token_input.textChanged.connect(
            self._update_file_token_example
        )

        format_file_name_token_example_lbl = QLabel("Example", self)
        self.format_file_name_token_example = QLineEdit(
            parent=parent, readOnly=True, frame=False
        )

        # layout
        filename_box_lbl = QLabel(
            """<span>Format <span style="font-weight: bold;">Filename</span> Tokens</span>""",
            self,
        )
        self.filename_box = QGroupBox()

        filename_example_section = self._build_indented_example_section(
            format_file_name_token_example_lbl, self.format_file_name_token_example
        )

        self.format_file_name_layout = self._build_token_layout(
            format_file_name_lbl,
            self.format_file_name_token_input,
            filename_example_section,
        )
        self.filename_box.setLayout(self.format_file_name_layout)
        self.filename_nested_layout = self._build_nested_groupbox_layout(
            filename_box_lbl, self.filename_box
        )

        # format release title
        # colon replace for title
        title_colon_replace_lbl, self.title_colon_replace = (
            self._build_colon_replace_combo(
                """<span><span style="font-weight: bold;">Title</span> Colon Replacement</span>""",
                self,
            )
        )
        self.title_colon_replace.currentIndexChanged.connect(
            self._update_title_token_example
        )

        format_release_title_lbl = QLabel("Token", self)
        format_release_title_lbl.setToolTip(
            "Select which tokens are used to generate the renamed file name"
        )
        self.format_release_title_input = QLineEdit(self)
        self.format_release_title_input.textChanged.connect(
            self._update_title_token_example
        )

        format_release_title_example_layout_lbl = QLabel("Example", self)
        self.format_release_title_example = QLineEdit(
            parent=parent, readOnly=True, frame=False
        )

        title_box_lbl = QLabel(
            """<span>Format <span style="font-weight: bold;">Title</span> Tokens</span>""",
            self,
        )
        self.title_box = QGroupBox()

        title_example_section = self._build_indented_example_section(
            format_release_title_example_layout_lbl, self.format_release_title_example
        )

        self.format_release_title_layout = self._build_token_layout(
            format_release_title_lbl,
            self.format_release_title_input,
            title_example_section,
            colon_replace_lbl=title_colon_replace_lbl,
            colon_replace=self.title_colon_replace,
        )
        self.title_box.setLayout(self.format_release_title_layout)
        self.title_nested_layout = self._build_nested_groupbox_layout(
            title_box_lbl, self.title_box
        )

        # token table
        self.token_table = TokenTable(
            self._get_file_tokens(), allow_edits=False, parent=self
        )
        self.token_table.main_layout.setContentsMargins(0, 0, 0, 0)

        self.token_table_box = QGroupBox("Tokens")
        self.token_table_layout = QVBoxLayout(self.token_table_box)
        self.token_table_layout.addWidget(self.token_table)

        # final layout
        self.add_widget(self.controls_box)
        self.add_layout(self.filename_nested_layout)
        self.add_layout(self.title_nested_layout)
        self.add_widget(self.token_table_box)
        self.add_layout(self.reset_layout, add_stretch=True)

        self._load_saved_settings()

    @Slot()
    def _update_file_token_example(self) -> None:
        self._update_example(
            token_str=self.format_file_name_token_input.text(),
            colon_replace=ColonReplace(self.fn_colon_replace.currentData()),
            file_name_mode=True,
            qline=self.format_file_name_token_example,
        )

    @Slot()
    def _update_title_token_example(self) -> None:
        self._update_example(
            token_str=self.format_release_title_input.text(),
            colon_replace=ColonReplace(self.title_colon_replace.currentData()),
            file_name_mode=False,
            qline=self.format_release_title_example,
        )

    def _detected_claims(self) -> FilenameClaims:
        """Claims the example filename carries, per the current switches."""
        return detect_filename_claims(
            [EXAMPLE_FILE_NAME.stem],
            self._current_claim_switches(),
            self.config.plugin_manager.custom_edition_info(
                enabled=self.config.settings.general.enable_plugins
            ),
        )

    def _update_example(
        self,
        token_str: str,
        colon_replace: ColonReplace,
        file_name_mode: bool,
        qline: QLineEdit,
        override_title_rules: list[tuple[str, str]] | None = None,
    ) -> str:
        user_tokens = {
            k: v
            for k, (v, ts) in self.config.settings.user_tokens.tokens.items()
            if TokenSelection(ts) is TokenSelection.FILE_TOKEN
        }
        format_str = TokenReplacer(
            media_input_obj=EXAMPLE_MEDIA_INPUT_PAYLOAD,
            token_string=token_str,
            jinja_engine=None,
            colon_replace=colon_replace,
            media_search_obj=EXAMPLE_SEARCH_PAYLOAD,
            flatten=True,
            file_name_mode=file_name_mode,
            token_type=FileToken,
            unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
            releasers_name=self.config.settings.general.releasers_name,
            title_clean_rules=self._get_live_title_clean_rules(),
            video_dynamic_range=self._get_live_video_dynamic_range(),
            override_title_rules=override_title_rules,
            user_tokens=user_tokens,
            override_tokens=self._preview_overrides(self._detected_claims()),
            flat_filters=self.config.plugin_manager.flat_filters(
                enabled=self.config.settings.general.enable_plugins
            ),
            custom_edition_info=self.config.plugin_manager.custom_edition_info(
                enabled=self.config.settings.general.enable_plugins
            ),
            custom_cut_names=self.config.plugin_manager.custom_cut_names(
                enabled=self.config.settings.general.enable_plugins
            ),
        )
        example_txt = qline.text()
        output = format_str.get_output()
        if output:
            example_txt = output
        self._update_qline_cursor_0(qline, example_txt)
        return example_txt

    def _update_all_examples(self) -> None:
        self._update_file_token_example()
        self._update_title_token_example()

    @Slot()
    def _load_saved_settings(self) -> None:
        """Applies user saved settings from the config"""
        # temporarily block signals until data is loaded
        self.format_file_name_token_input.blockSignals(True)
        self.fn_colon_replace.blockSignals(True)
        self.format_release_title_input.blockSignals(True)
        self.title_colon_replace.blockSignals(True)

        # load settings
        # initialize live cache with current config values
        self._live_title_clean_rules = None
        self._live_video_dynamic_range = None

        self.rename_check_box.setChecked(self.config.settings.movie.enabled)
        self.rename_disc_folder_check_box.setChecked(
            self.config.settings.disc.rename_root_folder
        )
        self._update_qline_cursor_0(
            self.bluray_name_token_input, self.config.settings.disc.bluray_name_token
        )
        self._update_qline_cursor_0(
            self.dvd_name_token_input, self.config.settings.disc.dvd_name_token
        )
        self._load_filename_colon_combo(
            self.fn_colon_replace,
            self.config.settings.movie.filename_colon_replace,
        )
        self.load_combo_box(
            self.title_colon_replace,
            ColonReplace,
            self.config.settings.movie.title_colon_replace,
        )
        self._load_claim_switches(self.config.settings.movie.claims)
        if self.config.settings.movie.filename_token.strip():
            self._update_qline_cursor_0(
                self.format_file_name_token_input,
                self.config.settings.movie.filename_token,
            )
        if self.config.settings.movie.title_token.strip():
            self._update_qline_cursor_0(
                self.format_release_title_input,
                self.config.settings.movie.title_token,
            )
        # unblock signals
        self.format_file_name_token_input.blockSignals(False)
        self.fn_colon_replace.blockSignals(False)
        self.format_release_title_input.blockSignals(False)
        self.title_colon_replace.blockSignals(False)
        self._update_all_examples()

    @Slot()
    def _save_settings(self) -> None:
        self.config.settings.movie.enabled = self.rename_check_box.isChecked()
        self.config.settings.disc.rename_root_folder = (
            self.rename_disc_folder_check_box.isChecked()
        )
        # a blank template would name nothing: keep the default instead
        self.config.settings.disc.bluray_name_token = (
            self.bluray_name_token_input.text().strip()
            or self.config.defaults.disc.bluray_name_token
        )
        self.config.settings.disc.dvd_name_token = (
            self.dvd_name_token_input.text().strip()
            or self.config.defaults.disc.dvd_name_token
        )
        self.config.settings.movie.filename_colon_replace = ColonReplace(
            self.fn_colon_replace.currentData()
        )
        self.config.settings.movie.claims = self._current_claim_switches()
        self.config.settings.movie.title_colon_replace = ColonReplace(
            self.title_colon_replace.currentData()
        )
        self.config.settings.movie.filename_token = (
            self.format_file_name_token_input.text()
        )
        self.config.settings.movie.title_token = self.format_release_title_input.text()
        self.updated_settings_applied.emit()

    def apply_defaults(self) -> None:
        self.rename_check_box.setChecked(self.config.defaults.movie.enabled)
        self.rename_disc_folder_check_box.setChecked(
            self.config.defaults.disc.rename_root_folder
        )
        self._update_qline_cursor_0(
            self.bluray_name_token_input, self.config.defaults.disc.bluray_name_token
        )
        self._update_qline_cursor_0(
            self.dvd_name_token_input, self.config.defaults.disc.dvd_name_token
        )
        self._select_colon(
            self.fn_colon_replace, self.config.defaults.movie.filename_colon_replace
        )
        self._load_claim_switches(self.config.defaults.movie.claims)
        self.format_file_name_token_input.setText(
            self.config.defaults.movie.filename_token
        )
        self._select_colon(
            self.title_colon_replace, self.config.defaults.movie.title_colon_replace
        )
        self.format_release_title_input.setText(self.config.defaults.movie.title_token)
        self.token_table.reset()

    @Slot()
    def _show_example_input_data(self) -> None:
        window = QDialog(self)
        set_top_parent_geometry(window)

        example_fn = QLineEdit(window, readOnly=True, text=str(EXAMPLE_FILE_NAME))

        example_mi = CodeEditor(
            line_numbers=False, wrap_text=False, mono_font=True, parent=window
        )
        example_mi.setReadOnly(True)
        example_mi.setPlainText(EXAMPLE_MEDIAINFO_OUTPUT_STR)

        layout = QVBoxLayout()
        layout.addWidget(
            QLabel('<span style="font-weight: bold;">Example Filename:</span>', window)
        )
        layout.addWidget(example_fn)
        layout.addWidget(
            QLabel('<span style="font-weight: bold;">Example MediaInfo:</span>', window)
        )
        layout.addWidget(example_mi)

        window.setLayout(layout)
        window.exec()

    def _build_indented_example_section(
        self, example_layout: QWidget, example_input: QWidget
    ) -> QWidget:
        """Create an indented section for example layout and input"""
        container = QWidget()
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(12, 0, 0, 0)
        container_layout.setSpacing(4)
        container_layout.addWidget(example_layout)
        container_layout.addWidget(example_input)
        return container

    @Slot()
    def _token_state_changed(self) -> None:
        self.token_table.populate_table(self._get_file_tokens(), False)
        self._update_file_token_example()

    @Slot(object)
    def _global_management_state_changed(self, data: dict[str, object]) -> None:
        """Handle real-time updates from global management settings"""
        title_clean_rules = data.get("title_clean_rules")
        if isinstance(title_clean_rules, list):
            self._live_title_clean_rules = cast(
                list[tuple[str, str]], title_clean_rules
            )
        video_dynamic_range = data.get("video_dynamic_range")
        if isinstance(video_dynamic_range, dict):
            self._live_video_dynamic_range = DynamicRangeSettings(
                **cast(DynamicRangeSettingsData, video_dynamic_range)
            )
        self._update_all_examples()

    def _get_file_tokens(self) -> list[TokenType]:
        user_tokens = [
            TokenType(f"{{{k}}}", self.config.settings.user_tokens.describe(k))
            for k, (_, t) in self.config.settings.user_tokens.tokens.items()
            if TokenSelection(t) is TokenSelection.FILE_TOKEN
        ]
        return sorted(Tokens().get_token_objects(FileToken)) + user_tokens

    def _get_live_title_clean_rules(self) -> list[tuple[str, str]]:
        """Get live title clean rules (from cache if available, otherwise from config)"""
        return (
            self._live_title_clean_rules
            if self._live_title_clean_rules is not None
            else self.config.settings.global_management.title_clean_rules
        )

    def _get_live_video_dynamic_range(self) -> DynamicRangeSettings:
        """Get live video dynamic range (from cache if available, otherwise from config)"""
        return (
            self._live_video_dynamic_range
            if self._live_video_dynamic_range is not None
            else self.config.settings.global_management.video_dynamic_range
        )

    @staticmethod
    def _build_colon_replace_combo(
        lbl_txt: str,
        parent: QWidget,
        options: Sequence[tuple[ColonReplace, str]] | None = None,
    ) -> tuple[QLabel, CustomComboBox]:
        """Build a colon-replacement combo.

        ``options`` defaults to every ColonReplace member, which is what the
        title side wants. The filename side passes FILENAME_COLON_OPTIONS:
        three members with their own labels, because "Keep" and "Delete"
        describe the enum rather than what a filename ends up looking like.
        """
        colon_replacement_lbl = QLabel(lbl_txt, parent)
        colon_replacement_lbl.setToolTip(
            "Select how NfoForge handles colon replacement"
        )
        colon_replacement_combo = CustomComboBox(
            disable_mouse_wheel=True, parent=parent
        )
        for colon_enum, label in options or [
            (member, str(member)) for member in ColonReplace
        ]:
            colon_replacement_combo.addItem(label, colon_enum)
        return colon_replacement_lbl, colon_replacement_combo

    @staticmethod
    def _build_token_layout(
        widget_1: QWidget,
        widget_2: QWidget,
        example_section: QWidget,
        colon_replace_lbl: QLabel | None = None,
        colon_replace: QComboBox | None = None,
        header_widgets: Sequence[QWidget] | None = None,
        footer_widgets: Sequence[QWidget] | None = None,
        margins: tuple[int, int, int, int] | None = None,
    ) -> QVBoxLayout:
        """margins (tuple[int, int, int, int] | None, optional): Left, top, right, bottom

        The colon widgets are optional: filename colon handling moved into
        Controls, so only the title box still carries its own.
        """
        layout = QVBoxLayout()
        if margins:
            layout.setContentsMargins(*margins)
        if header_widgets:
            for hw in header_widgets:
                layout.addWidget(hw)
        if colon_replace_lbl is not None and colon_replace is not None:
            layout.addWidget(colon_replace_lbl)
            layout.addWidget(colon_replace, stretch=1)
            layout.addWidget(build_h_line((6, 1, 6, 1)))
        layout.addWidget(widget_1)
        layout.addWidget(widget_2)
        layout.addWidget(example_section)
        if footer_widgets:
            for fw in footer_widgets:
                layout.addWidget(fw)
        return layout

    @staticmethod
    def _update_qline_cursor_0(widget: QLineEdit, txt: str) -> None:
        widget.setText(txt)
        widget.setCursorPosition(0)
        widget.setToolTip(txt)

    @staticmethod
    def _build_nested_groupbox_layout(widget1: QWidget, box: QGroupBox) -> QVBoxLayout:
        """Builds a nested layout for the group box and another widget to be very close"""
        nested_layout = QVBoxLayout()
        nested_layout.setContentsMargins(0, 0, 0, 0)
        nested_layout.setSpacing(0)
        nested_layout.addWidget(widget1)
        nested_layout.addWidget(box)
        return nested_layout
