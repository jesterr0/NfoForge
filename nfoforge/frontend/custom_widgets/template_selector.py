from collections.abc import Callable
from os import PathLike
from pathlib import Path
from typing import TYPE_CHECKING

from jinja2.exceptions import TemplateSyntaxError
from PySide6.QtCore import QSize, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QAction, QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QMenu,
    QMessageBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from nfoforge.backend.template_selector import TemplateSelectorBackEnd
from nfoforge.backend.token_replacer import TokenReplacer
from nfoforge.backend.tokens import Tokens, TokenType
from nfoforge.backend.utils.token_utils import get_prompt_tokens
from nfoforge.backend.utils.token_validation import (
    build_unknown_token_pattern,
    find_unknown_tokens,
)
from nfoforge.config.config import ConfigManager
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.frontend.custom_widgets.basic_code_editor import (
    CodeEditor,
    HighlightKeywords,
)
from nfoforge.frontend.custom_widgets.combo_box import CustomComboBox
from nfoforge.frontend.custom_widgets.menu_button import CustomButtonMenu
from nfoforge.frontend.custom_widgets.prompt_token_editor_dialog import (
    PromptTokenEditorDialog,
)
from nfoforge.frontend.custom_widgets.token_table import TokenTable
from nfoforge.frontend.global_signals import GSigs
from nfoforge.frontend.utils.qtawesome_theme_swapper import QTAThemeSwap
from nfoforge.frontend.wizards.sandbox_wizard import SandboxMainWindow
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.payloads.series import build_series_release_info
from nfoforge.plugins.api import TokenReplaceRequest

if TYPE_CHECKING:
    from nfoforge.frontend.windows.main_window import MainWindow


def saved_status_message(unknown_count: int) -> str:
    """The status tip shown after a template is saved.

    The count is advisory: the save has already happened by the time this is
    shown, and an unrecognized token never prevents one.
    """
    if not unknown_count:
        return "Saved template"
    noun = "token" if unknown_count == 1 else "tokens"
    return f"Saved template - {unknown_count} unrecognized {noun}"


class TokenTableWindow(QWidget):
    def __init__(
        self, parent: QWidget, on_close: Callable[[QCloseEvent], None]
    ) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self._on_close = on_close

    def closeEvent(self, event: QCloseEvent) -> None:
        self._on_close(event)


class TemplateSelector(QWidget):
    destroy_token_window = Signal()
    hide_parent = Signal(bool)

    def __init__(
        self,
        config: ConfigManager,
        context: ProcessingContext,
        sandbox: bool,
        main_window: "MainWindow",
        parent: QWidget | None = None,
        toggle_prompt_tokens: QCheckBox | None = None,
    ) -> None:
        """
        Initialize the TemplateSelector.

        Args:
            config: Configuration object
            context: Processing context containing media data
            sandbox: Whether this is running in sandbox mode
            main_window: Reference to main window
            parent: Parent widget
            toggle_prompt_tokens: Checkbox that controls prompt token behavior in sandbox mode.
                                Only used when sandbox=True.
        """
        super().__init__(parent)

        self.config = config
        self.context = context
        self.sandbox = sandbox
        self.toggle_prompt_tokens = toggle_prompt_tokens
        self.main_window = main_window
        self.sorted_tokens = self._get_file_tokens()
        GSigs().token_state_changed.connect(self._token_state_changed)
        GSigs().templates_changed.connect(self._templates_changed_elsewhere)

        self.backend = TemplateSelectorBackEnd()
        self.templates = self.backend.templates
        self.template_index_map = self.create_template_index_map()
        self.old_text: str | None = None
        self._static_highlights: list[HighlightKeywords] = []
        self._warning_color: str = ""
        self.unknown_tokens: set[str] = set()
        self._unknown_token_timer = QTimer(self, singleShot=True, interval=400)
        self._unknown_token_timer.timeout.connect(self._refresh_unknown_tokens)
        self.cached_sandbox_prompt_tokens: dict[str, str] | None = None
        self._del_timer = QTimer(self, singleShot=True, interval=3000)
        self._del_timer.timeout.connect(self._del_timer_done)

        self.token_btn = QToolButton(self)
        QTAThemeSwap().register(
            self.token_btn, "ph.squares-four-light", icon_size=QSize(24, 24)
        )
        self.token_btn.setCheckable(True)
        self.token_btn.clicked.connect(self.show_tokens)
        self.token_window = None

        self.template_combo: QComboBox = CustomComboBox(True)
        self.template_combo.currentIndexChanged.connect(self.selection_changed)

        self.new_btn = QToolButton(self)
        QTAThemeSwap().register(
            self.new_btn, "ph.plus-circle-light", icon_size=QSize(24, 24)
        )
        self.new_btn.setToolTip("Create a new template")
        self.new_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        # menu to control template type
        self.template_new_menu = QMenu(self.new_btn)
        _new_mv_action = self.template_new_menu.addAction("New Movie Template")
        _new_mv_action.triggered.connect(self.new_mv_template)
        _new_series_action = self.template_new_menu.addAction("New Series Template")
        _new_series_action.triggered.connect(self.new_series_template)

        # set above menu to button
        self.new_btn.setMenu(self.template_new_menu)

        self.popup_button = CustomButtonMenu(parent=self)
        QTAThemeSwap().register(
            self.popup_button, "ph.check-square-light", icon_size=QSize(24, 24)
        )
        self.popup_button.setText("Trackers")
        self.popup_button.item_changed.connect(self._tracker_toggled)

        self.save_btn = QToolButton(self)
        QTAThemeSwap().register(
            self.save_btn, "ph.floppy-disk-light", icon_size=QSize(24, 24)
        )
        self.save_btn.setToolTip("Save current template changes")
        self.save_btn.clicked.connect(self.save_template)

        self.del_btn = QToolButton(self)
        QTAThemeSwap().register(
            self.del_btn, "ph.trash-simple-light", icon_size=QSize(24, 24)
        )
        self.del_btn.setToolTip("Delete current template")
        self.del_btn.clicked.connect(self.delete_template)

        v_line = QFrame(self)
        v_line.setFrameShape(QFrame.Shape.VLine)
        v_line.setFrameShadow(QFrame.Shadow.Raised)

        self.preview_btn = QToolButton(self)
        QTAThemeSwap().register(
            self.preview_btn, "ph.eye-light", icon_size=QSize(24, 24)
        )
        if not self.sandbox:
            self.preview_btn.setToolTip("Preview template with applied changes")
        else:
            self.preview_btn.setToolTip(
                "Preview template with applied changes in sandbox mode"
            )
        self.preview_btn.setCheckable(True)
        self.preview_btn.clicked.connect(self.preview_template)

        # sandbox reset control
        self.reset_sandbox_cache = QToolButton(self)
        self.reset_sandbox_cache.setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup
        )
        QTAThemeSwap().register(
            self.reset_sandbox_cache, "ph.list-light", icon_size=QSize(24, 24)
        )
        self.reset_sandbox_cache.setToolTip(
            "Reset input file to allow sandbox to open a new file"
        )
        self.reset_sandbox_cache.hide()

        reset_cache_menu = QMenu(self.reset_sandbox_cache)
        self.reset_sandbox_cache.setMenu(reset_cache_menu)
        clear_sandbox_input = QAction("Clear Sandbox Input", self)
        clear_sandbox_input.triggered.connect(self.reset_sandbox_preview_cache)
        clear_sandbox_input_and_cache = QAction(
            "Clear Sandbox Input + Prompt Tokens", self
        )
        clear_sandbox_input_and_cache.triggered.connect(
            self._clear_sandbox_input_prompt_tokens_cache
        )
        reset_cache_menu.addAction(clear_sandbox_input)
        reset_cache_menu.addAction(clear_sandbox_input_and_cache)

        self.max_btn = QToolButton(self)
        QTAThemeSwap().register(
            self.max_btn, "ph.corners-out-light", icon_size=QSize(24, 24)
        )
        self.max_btn.setToolTip("Pop out window of template")
        self.max_btn.clicked.connect(self.maximize_template)
        self.max_btn.setCheckable(True)

        self.template_control_layout = QHBoxLayout()
        self.template_control_layout.addWidget(self.token_btn)
        self.template_control_layout.addWidget(self.template_combo)
        self.template_control_layout.addWidget(self.popup_button)
        self.template_control_layout.addWidget(self.new_btn)
        self.template_control_layout.addWidget(self.save_btn)
        self.template_control_layout.addWidget(self.del_btn)
        self.template_control_layout.addWidget(v_line)
        self.template_control_layout.addWidget(self.preview_btn)
        self.template_control_layout.addWidget(self.reset_sandbox_cache)
        self.template_control_layout.addWidget(self.max_btn)

        self.text_edit = CodeEditor(
            line_numbers=True, wrap_text=False, mono_font=True, parent=self
        )
        self.text_edit.save_contents.connect(self.save_template)
        self.text_edit.textChanged.connect(self._unknown_token_timer.start)

        self.main_layout = QVBoxLayout(self)
        self.main_layout.addLayout(self.template_control_layout)
        self.main_layout.addWidget(self.text_edit)

        self.modal: QWidget | None = None
        self.modal_h_layout: QHBoxLayout | None = None
        self.modal_layout: QVBoxLayout | None = None
        self.token_table: QWidget | None = None
        self.token_table_window: QWidget | None = None
        self.destroy_token_window.connect(self._destroy_token_window)

    def get_selected_template_name(self) -> str:
        return self.template_combo.currentText()

    def set_syntax_highlights(
        self, patterns: list[HighlightKeywords], warning_color: str
    ) -> None:
        """Set the editor's static highlight patterns.

        Stored rather than passed straight through, because the unknown-token
        highlight is appended to this list on every recompute and would
        otherwise be lost whenever a caller reapplies the static patterns.

        Every color, including `warning_color`, comes from the caller -- the
        same as the three static delimiter colors, which arrive already
        baked into `patterns`. This widget holds no config knowledge about
        colors of its own.
        """
        self._static_highlights = list(patterns)
        self._warning_color = warning_color
        self._apply_highlights()

    @Slot()
    def _refresh_unknown_tokens(self) -> None:
        """Recompute the unknown-token set and reapply the highlights.

        Advisory only: this never blocks an edit, a save, or a preview. While
        the preview is showing, the editor holds rendered output rather than
        template source, so the check is skipped.
        """
        if self.preview_btn.isChecked():
            return

        self.unknown_tokens = find_unknown_tokens(
            self.text_edit.toPlainText(),
            self.context.jinja_engine.environment,
        )
        self._apply_highlights()

    def _apply_highlights(self) -> None:
        patterns = list(self._static_highlights)
        unknown_pattern = build_unknown_token_pattern(self.unknown_tokens)
        if unknown_pattern is not None and self._warning_color:
            # Appended last so it overrides the variable color on the same
            # span: the highlighter applies patterns in order and later
            # `setFormat` calls overwrite earlier ones.
            patterns.append(
                HighlightKeywords(unknown_pattern, self._warning_color, False)
            )
        self.text_edit.highlight_keywords(patterns)

    def create_template_index_map(self) -> dict[str, int]:
        return {name: i for i, name in enumerate(self.backend.templates.keys())}

    def load_templates(self) -> None:
        self.template_combo.clear()
        templates = self.backend.load_templates()
        if templates:
            self.template_combo.addItems(tuple(templates.keys()))
            self.template_index_map = self.create_template_index_map()
        self._update_tracker_toggles()
        # INFO: if we wanted to load last used template or a default template we could do it here
        # self.template_combo.setCurrentIndex(
        #     self.template_index_map[self.config.settings.nfo_template]
        # )

    def _update_tracker_toggles(self) -> None:
        selected_template = self.template_combo.currentText()
        trackers = [
            (
                str(tracker),
                tracker_settings.nfo_template == selected_template
                if selected_template
                else False,
            )
            for tracker, tracker_settings in self.config.settings.trackers.by_selection().items()
        ]
        self.popup_button.update_items(trackers)
        if not selected_template:
            self.popup_button.setDisabled(True)
        else:
            self.popup_button.setDisabled(False)

    def read_template(self) -> None:
        self.text_edit.clear()
        get_template = self.backend.read_template(
            idx=self.template_combo.currentIndex()
        )
        if get_template is not None:
            self.text_edit.setPlainText(get_template)

    @Slot(tuple)
    def _tracker_toggled(self, data: tuple[str, bool]) -> None:
        tracker, toggled = data
        if toggled:
            self.config.settings.trackers.by_selection()[
                TrackerSelection(tracker)
            ].nfo_template = self.template_combo.currentText()
        else:
            self.config.settings.trackers.by_selection()[
                TrackerSelection(tracker)
            ].nfo_template = ""
        self.config.save()

    @Slot()
    def show_tokens(self) -> None:
        if self.token_btn.isChecked():
            self.token_table_window = TokenTableWindow(
                self, self.close_token_table_window
            )
            self.token_table_window.setWindowTitle("Tokens")
            self.token_table_window.setMinimumSize(600, 400)
            self.token_table_window.setWindowFlag(
                Qt.WindowType.WindowMinimizeButtonHint, False
            )
            layout = QVBoxLayout()
            layout.addWidget(
                TokenTable(
                    tokens=self.sorted_tokens,
                    remove_brackets=True,
                )
            )
            self.token_table_window.setLayout(layout)
            self.token_table_window.show()
        elif not self.token_btn.isChecked() and self.token_table_window:
            self.token_table_window.close()
            self.token_table_window = None

    def close_token_table_window(self, event: QCloseEvent) -> None:
        if self.token_table_window:
            self.token_btn.setChecked(False)
            event.accept()
            self.token_table_window = None

    def _destroy_token_window(self) -> None:
        if self.token_table_window:
            self.token_table_window.close()

    @Slot(int)
    def selection_changed(self, _: int) -> None:
        self.preview_btn.setChecked(False)
        self.old_text = None
        self.read_template()
        self._update_tracker_toggles()
        self._del_timer_stop()

    @Slot(bool)
    def new_mv_template(self, _checked: bool) -> None:
        self.new_template(MediaType.MOVIE)

    @Slot(bool)
    def new_series_template(self, _checked: bool) -> None:
        self.new_template(MediaType.SERIES)

    @Slot()
    def new_template(self, media_type: MediaType) -> None:
        template, _ = QFileDialog.getSaveFileName(
            parent=self,
            caption=f"Choose {media_type.lower()} template name",
            filter="*.txt",
            dir=str(self.backend.template_dir),
        )
        if template:
            if not template.endswith(".txt"):
                template += ".txt"
            new = self.backend.create_template(template, media_type)
            self.load_templates()
            index = self.template_index_map.get(new.stem, -1)
            self.template_combo.setCurrentIndex(index)
            GSigs().templates_changed.emit()

    @Slot(str)
    def save_template(self, _data: str | None = None) -> None:
        # uncheck the preview button before safe if checked to prevent overwriting the template with
        # the preview data
        if self.preview_btn.isChecked():
            self.preview_btn.setChecked(False)
            self.preview_template()

        if self.template_combo.currentIndex() != -1:
            selected_name = self.template_combo.currentText()
            selected_template = self.backend.templates.get(selected_name)
            if selected_template is None:
                # gone from the cache -- most likely deleted through another
                # open template editor since this combo was last refreshed
                QMessageBox.warning(
                    self,
                    "Template Missing",
                    f"'{selected_name}' no longer exists, so it can't be saved. "
                    "It may have been deleted in another window.",
                )
                self.load_templates()
                return
            self.backend.save_template(selected_template, self.text_edit.toPlainText())
            self._refresh_unknown_tokens()
            GSigs().main_window_update_status_tip.emit(
                saved_status_message(len(self.unknown_tokens)), 3000
            )

    @Slot()
    def delete_template(self) -> None:
        if self.template_combo.currentIndex() == -1:
            return

        if self._del_timer.isActive():
            self._del_timer.stop()
            self._del_timer_done()
            selected_name = self.template_combo.currentText()
            selected_template = self.backend.templates.get(selected_name)
            if selected_template is None:
                # already gone -- likely deleted through another open
                # template editor before this confirm click landed
                self.load_templates()
                return
            if not self._template_in_use(selected_template):
                return
            self.backend.delete_template(selected_template)
            self.load_templates()
            self.template_combo.setCurrentIndex(0)
            GSigs().templates_changed.emit()
        else:
            self._del_timer.start()
            self.del_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.del_btn.setText("Confirm?")

    def _del_timer_stop(self) -> None:
        if self._del_timer.isActive():
            self._del_timer.stop()
            self._del_timer_done()

    @Slot()
    def _del_timer_done(self) -> None:
        self.del_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.del_btn.setText("")

    @Slot()
    def _templates_changed_elsewhere(self) -> None:
        """Resync after another open TemplateSelector created or deleted a template.

        Each TemplateSelector owns its own TemplateSelectorBackEnd cache over
        the same templates directory -- the wizard's "Configure NFO Templates"
        dialog and the Settings > Templates page are separate instances, for
        example -- so a delete/create made through one leaves every other one
        pointing at a stale template list until this runs. Left unhandled,
        saving/reading against a template deleted elsewhere used to raise
        FileNotFoundError; now the backend degrades to None, but the dead
        entry would otherwise still linger in this combo box indefinitely.
        """
        previous_name = self.template_combo.currentText()
        has_unsaved_text = bool(self.text_edit.toPlainText())

        self.backend.load_templates()
        templates = self.backend.templates

        if previous_name and previous_name in templates:
            # still on disk: refresh the item list (so templates added or
            # removed elsewhere show up) without disturbing the active
            # selection or any unsaved edits sitting in the editor
            self.template_combo.blockSignals(True)
            self.template_combo.clear()
            self.template_combo.addItems(tuple(templates.keys()))
            self.template_index_map = self.create_template_index_map()
            self.template_combo.setCurrentIndex(self.template_index_map[previous_name])
            self.template_combo.blockSignals(False)
            self._update_tracker_toggles()
            return

        # either nothing was selected, or what was selected here just got
        # deleted elsewhere -- there is nothing left to preserve
        if previous_name and has_unsaved_text:
            GSigs().main_window_update_status_tip.emit(
                f"'{previous_name}' was deleted in another window; "
                "discarding its unsaved changes",
                5000,
            )
        self._del_timer_stop()
        self.preview_btn.setChecked(False)
        self.load_templates()

    def template_edited(self) -> bool:
        get_template = self.backend.read_template(
            idx=self.template_combo.currentIndex()
        )
        if get_template is not None:
            if self.text_edit.toPlainText() != get_template:
                return True
        return False

    def _template_in_use(self, selected_template: PathLike[str]) -> bool:
        toggled_trackers = [
            str(tracker)
            for tracker, tracker_settings in self.config.settings.trackers.by_selection().items()
            if tracker_settings.nfo_template == Path(selected_template).stem
        ]

        if not toggled_trackers:
            return True

        if (
            QMessageBox.question(
                self,
                "Confirm Deletion",
                f"Tracker(s) {', '.join(toggled_trackers)} currently utilizes this template. "
                "Are you sure you want to delete it?",
            )
            == QMessageBox.StandardButton.No
        ):
            return False

        for detected_tracker in toggled_trackers:
            self.config.settings.trackers.by_selection()[
                TrackerSelection(detected_tracker)
            ].nfo_template = ""
        self.config.save()

        return True

    @Slot()
    def preview_template(self) -> None:
        if self.template_combo.currentIndex() == -1:
            self.preview_btn.setChecked(False)
            return

        if self.preview_btn.isChecked():
            if self.sandbox:
                if (
                    not self.context.media_input.input_path
                    or not self.context.media_search.title
                ):
                    self.sandbox_wizard = SandboxMainWindow(
                        self.config, self.context, self
                    )
                    if self.sandbox_wizard.exec() == QDialog.DialogCode.Rejected:
                        self.preview_btn.setChecked(False)
                        self.text_edit.setReadOnly(False)
                        return

            if not self.context.media_input.input_path:
                self.preview_btn.setChecked(False)
                raise FileNotFoundError("No input path to check template")

            if self.sandbox and not self.reset_sandbox_cache.isVisible():
                self.reset_sandbox_cache.show()

            user_tokens = {
                k: v for k, (v, _) in self.config.settings.user_tokens.tokens.items()
            }

            self.text_edit.setReadOnly(True)
            self.old_text = self.text_edit.toPlainText()

            # gather prompt tokens
            prompt_tokens = None
            if self.old_text:
                should_process_prompt_tokens = True

                # in sandbox mode, check if prompt tokens are disabled
                if self.sandbox and self.toggle_prompt_tokens:
                    should_process_prompt_tokens = self.toggle_prompt_tokens.isChecked()

                if should_process_prompt_tokens:
                    prompt_tokens = get_prompt_tokens(self.old_text)

            if prompt_tokens:
                # build dict (use cached value if present, else "")
                tokens_dict = {
                    token: (
                        self.cached_sandbox_prompt_tokens.get(token, "")
                        if self.cached_sandbox_prompt_tokens
                        else ""
                    )
                    for token in prompt_tokens
                }
                # remove any cached tokens not in the template
                if self.cached_sandbox_prompt_tokens:
                    self.cached_sandbox_prompt_tokens = {
                        k: v
                        for k, v in self.cached_sandbox_prompt_tokens.items()
                        if k in prompt_tokens
                    }
                prompt = PromptTokenEditorDialog(
                    items=tokens_dict,
                    warn_missing=self.config.settings.widgets.prompt_token_editor_warn_on_missing,
                    parent=self,
                )
                if prompt.exec() == QDialog.DialogCode.Accepted:
                    if (
                        prompt.warn_on_missing.isChecked()
                        != self.config.settings.widgets.prompt_token_editor_warn_on_missing
                    ):
                        self.config.settings.widgets.prompt_token_editor_warn_on_missing = prompt.warn_on_missing.isChecked()
                        self.config.save()
                    prompt_results = prompt.get_results()
                    self.cached_sandbox_prompt_tokens = prompt_results
                    if prompt_results:
                        user_tokens.update(prompt_results)
                else:
                    self.text_edit.setPlainText(self.old_text if self.old_text else "")
                    self.preview_btn.setChecked(False)
                    self.text_edit.setReadOnly(False)
                    return

            nfo = ""
            try:
                release_info = build_series_release_info(self.context.media_input)
                token_replacer = TokenReplacer(
                    media_input_obj=self.context.media_input,
                    jinja_engine=self.context.jinja_engine,
                    token_string=self.old_text,
                    media_search_obj=self.context.media_search,
                    season_number=release_info.season,
                    season_end=release_info.season_end,
                    episode_number=(
                        release_info.episode_start if not release_info.is_pack else None
                    ),
                    episode_format=release_info.episode_format,
                    multi_episode_style=self.config.settings.series.multi_episode_style,
                    releasers_name=self.config.settings.general.releasers_name,
                    group_tag=self.config.settings.general.release_group,
                    dummy_screen_shots=False
                    if self.context.shared_data.url_data
                    or self.context.shared_data.loaded_images
                    else True,
                    release_notes=self.context.shared_data.release_notes,
                    encode_logs=self.context.shared_data.encode_logs,
                    edition_override=self.context.shared_data.dynamic_data.get(
                        "edition_override"
                    ),
                    frame_size_override=self.context.shared_data.dynamic_data.get(
                        "frame_size_override"
                    ),
                    title_clean_rules=self.config.settings.global_management.title_clean_rules,
                    video_dynamic_range=self.config.settings.global_management.video_dynamic_range,
                    user_tokens=user_tokens,
                )
                output = token_replacer.get_output()
                if output:
                    nfo = output
                    if not isinstance(nfo, str):
                        raise ValueError("NFO should be an instance of string")
            except TemplateSyntaxError as syntax_error:
                QMessageBox.warning(
                    self,
                    "Template Error",
                    f"Syntax Error in template: {syntax_error.message} at line {syntax_error.lineno}",
                )
                self.preview_btn.setChecked(False)
                self.text_edit.setReadOnly(False)
                return
            except Exception:
                self.preview_btn.setChecked(False)
                self.text_edit.setReadOnly(False)
                raise

            self.text_edit.setPlainText(self._apply_token_replacer_plugin(nfo))
        else:
            self.text_edit.setReadOnly(False)
            self.text_edit.setPlainText(self.old_text if self.old_text else "")

    def _apply_token_replacer_plugin(self, nfo: str) -> str:
        """Fill the token replacer plugin's tokens for the preview.

        Returns the NFO unchanged when no plugin applies, when the template does
        not belong to exactly one tracker, or when the plugin fails. A preview is
        not a run: a plugin that cannot render here must not stop the user
        editing, so a failure is reported and the host's own output kept.
        """
        if not self.config.settings.general.enable_plugins:
            return nfo
        token_replacer_plugin = self.config.settings.plugins.token_replacer
        if not token_replacer_plugin:
            return nfo
        record = self.config.plugin_manager.get(token_replacer_plugin)
        if record is None or record.definition.token_replacer is None:
            return nfo

        selected_template = self.template_combo.currentText()
        tracker_s = [
            tracker
            for tracker, tracker_settings in self.config.settings.trackers.by_selection().items()
            if tracker_settings.nfo_template == selected_template
        ]
        # processing always calls the plugin for exactly one tracker, so a template
        # shared by several (or wired to none) has no format to render as: leave
        # its tokens alone rather than guess one
        if len(tracker_s) != 1:
            return nfo

        try:
            return self.config.plugin_manager.replace_tokens(
                token_replacer_plugin,
                TokenReplaceRequest(
                    config=self.config,
                    context=self.context,
                    text=nfo,
                    trackers=tracker_s,
                    tracker_images=None,
                    formatted_screens=None,
                    preview=True,
                ),
            )
        except Exception as plugin_error:
            # reported rather than swallowed: leaving the tokens raw without a word
            # is what makes a working template look broken
            LOG.warning(
                LOG.LOG_SOURCE.FE,
                f"Token replacer plugin failed during preview: {plugin_error}",
            )
            QMessageBox.warning(
                self,
                "Plugin Preview",
                "The token replacer plugin could not fill its tokens in this "
                f"preview, so they are left as they are.\n\n{plugin_error}",
            )
            return nfo

    @Slot()
    def maximize_template(self) -> None:
        if self.max_btn.isChecked():
            if self.token_table_window:
                self.token_table_window.close()
            self.token_btn.setChecked(False)
            self.token_btn.setDisabled(True)

            self.main_layout.removeItem(self.template_control_layout)
            self.main_layout.removeWidget(self.text_edit)

            self.modal = QWidget()
            self.modal_layout = QVBoxLayout(self.modal)
            self.modal_h_layout = QHBoxLayout()
            self.token_table = TokenTable(
                tokens=self.sorted_tokens,
                remove_brackets=True,
            )
            self.modal_h_layout.addWidget(self.token_table, stretch=4)
            self.modal_h_layout.addWidget(self.text_edit, stretch=10)
            self.modal_layout.addLayout(self.template_control_layout)
            self.modal_layout.addLayout(self.modal_h_layout)
            self.modal.setLayout(self.modal_layout)
            self.modal.setWindowFlag(Qt.WindowType.Window)
            self.modal.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
            self.modal.setWindowModality(Qt.WindowModality.ApplicationModal)
            self.modal.showMaximized()
            self.hide_parent.emit(True)
        else:
            self.token_btn.setDisabled(False)

            if self.modal_layout:
                self.modal_layout.removeItem(self.template_control_layout)
            if self.modal_h_layout:
                self.modal_h_layout.removeWidget(self.text_edit)
            self.main_layout.addLayout(self.template_control_layout)
            self.main_layout.addWidget(self.text_edit)
            if self.modal:
                self.modal.close()
                self.modal = None
            self.modal_layout = None
            self.modal_h_layout = None
            self.hide_parent.emit(False)

    @Slot()
    def _token_state_changed(self) -> None:
        self.sorted_tokens = self._get_file_tokens()

    def _get_file_tokens(self) -> list[TokenType]:
        user_tokens = [
            TokenType(f"{{{k}}}", self.config.settings.user_tokens.describe(k))
            for k in self.config.settings.user_tokens.tokens.keys()
        ]
        return sorted(Tokens().get_token_objects()) + user_tokens

    @Slot(bool)
    def _clear_sandbox_input_prompt_tokens_cache(self, _: bool) -> None:
        self.reset_sandbox_preview_cache(True)

    def reset_sandbox_preview_cache(self, reset_tokens: bool = False) -> None:
        if self.preview_btn.isChecked():
            self.preview_btn.setChecked(False)
            self.preview_template()
        self.context.media_input.reset()
        self.context.media_search.reset()
        if reset_tokens:
            self.cached_sandbox_prompt_tokens = None
        self.reset_sandbox_cache.hide()
        self._del_timer_stop()
