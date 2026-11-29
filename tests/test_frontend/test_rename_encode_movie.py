from pathlib import Path
from typing import cast

from pymediainfo import MediaInfo
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog
import pytest

from nfoforge.backend.rename_encode import RenameEncodeBackEnd
from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import ConfigPaths
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.core.rename.choices import rename_override_tokens
from nfoforge.core.rename.movie import detect_movie_choices
from nfoforge.enums.media_type import MediaType
from nfoforge.frontend.wizards.rename_encode import RenameEncode
from nfoforge.payloads.media_inputs import MediaInputPayload
from nfoforge.payloads.media_search import MediaSearchPayload
from tests.repo_paths import build_app_paths


def _paths(tmp_path: Path) -> ConfigPaths:
    return build_app_paths(tmp_path)


def _make_movie_rename_page(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    file_path: Path = Path("Movie.2020.mkv"),
    file_list: list[Path] | None = None,
) -> RenameEncode:
    monkeypatch.setattr(
        "nfoforge.config.config.FindDependencies.update_dependencies",
        lambda self, dependencies: None,
    )

    manager = ConfigManager("test", _paths(tmp_path))

    media_input = MediaInputPayload(
        input_path=Path("Movie Folder"),
        media_type=MediaType.MOVIE,
        file_list=file_list if file_list is not None else [file_path],
    )
    media_search = MediaSearchPayload(media_type=MediaType.MOVIE, title="Movie Title")
    context = ProcessingContext(media_input=media_input, media_search=media_search)

    return RenameEncode(config=manager, context=context, parent=None)


def test_proper_reason_combo_line_edit_gets_its_own_placeholder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression guard: in __init__, the local variable
    `proper_reason_combo_line_edit` was wired to
    `repack_reason_combo.lineEdit()` instead of
    `proper_reason_combo.lineEdit()`, so `proper_reason_combo`'s line edit
    never received its intended placeholder text (it isn't stored as a
    `self` attribute, so we assert on the resulting placeholder instead)."""
    page = _make_movie_rename_page(tmp_path, monkeypatch)

    proper_line_edit = page.proper_reason_combo.lineEdit()
    repack_line_edit = page.repack_reason_combo.lineEdit()

    assert proper_line_edit is not repack_line_edit
    assert proper_line_edit.placeholderText() == page.REASON_STR
    assert repack_line_edit.placeholderText() == page.REASON_STR


def test_confirmed_folder_and_file_rename_updates_payload_asynchronously(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_directory = tmp_path / "Old Movie"
    source_directory.mkdir()
    source = source_directory / "old.mkv"
    source.write_text("data")
    target_directory = tmp_path / "Movie.2020"
    target = target_directory / "Movie.2020.mkv"

    page = _make_movie_rename_page(tmp_path, monkeypatch, source)
    page.context.media_input.input_path = source_directory
    page.context.media_input.file_list_mediainfo = {source: cast(MediaInfo, object())}
    page.context.media_input.working_dir = tmp_path / "work"
    page._input_ext = ".mkv"
    page.output_entry.setText("Movie.2020")

    monkeypatch.setattr(page, "_name_validations", lambda: True)
    monkeypatch.setattr(page, "_quality_validations", lambda: True)
    monkeypatch.setattr(
        "nfoforge.frontend.wizards.rename_encode.RenamePreviewDialog.exec",
        lambda self: QDialog.DialogCode.Accepted,
    )

    assert page.validatePage() is False
    for _ in range(80):
        if not page._rename_operation.is_running:
            break
        QTest.qWait(25)

    assert page._advance_after_rename is True
    assert page.context.media_input.input_path == target_directory
    assert page.context.media_input.file_list == [target]
    assert target.is_file()
    assert not source_directory.exists()


def test_failed_render_clears_stale_generated_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _make_movie_rename_page(tmp_path, monkeypatch)
    page._input_ext = ".mkv"
    page.output_entry.setText("Stale.Name")
    monkeypatch.setattr(
        RenameEncodeBackEnd,
        "media_renamer",
        lambda self, **kwargs: None,
    )

    page.update_generated_name()

    assert page.output_entry.text() == ""
    assert page._input_ext is None


def test_hybrid_is_pre_ticked_from_the_filename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # HYBRID had no pre-tick, so the claim was invisible until the user
    # found the checkbox.
    page = _make_movie_rename_page(
        tmp_path,
        monkeypatch,
        file_path=Path("Movie.2024.HYBRID.1080p.BluRay.x264-GRP.mkv"),
    )

    page.initializePage()

    assert page.hybrid_checkbox.isChecked() is True


def test_extras_in_the_folder_do_not_erase_the_films_claims(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A movie's file_list can hold more than one file: the input page has no
    media-type branch, so a folder with an Extras subfolder yields several
    videos. The page pre-fills from the film alone but re-detected across the
    whole list under the pack-agreement rule, so switching Quality to a disc
    source silently cleared the REMUX tick the film had earned."""
    page = _make_movie_rename_page(
        tmp_path,
        monkeypatch,
        file_list=[
            Path("Movie.2024.1080p.BluRay.REMUX.AVC-GRP.mkv"),
            Path("Deleted-Scenes.mkv"),
            Path("Bloopers.mkv"),
        ],
    )

    assert page._detected_claims().remux == "REMUX"  # pyright: ignore[reportPrivateUsage]


def test_claims_are_pre_filled_from_the_filename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _make_movie_rename_page(
        tmp_path,
        monkeypatch,
        file_path=Path(
            "Movie.2024.Directors.Cut.IMAX.REPACK.1080p.BluRay.x264-GRP.mkv"
        ),
    )

    page.initializePage()

    assert page.edition_combo.currentText() == "Directors Cut"
    assert page.frame_size_combo.currentText() == "IMAX"
    assert page.re_release_combo.currentText() == "REPACK"


def test_a_switched_off_category_is_not_pre_filled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _make_movie_rename_page(
        tmp_path,
        monkeypatch,
        file_path=Path("Movie.2024.IMAX.REPACK.1080p.BluRay.x264-GRP.mkv"),
    )
    page.config.settings.movie.claims.frame_size = False

    page.initializePage()

    assert page.frame_size_combo.currentText() == ""
    assert page.re_release_combo.currentText() == "REPACK"


def test_a_plugin_localization_override_survives_a_switched_off_category(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The claims switches govern what is read out of a filename. A plugin's
    value comes from evidence of its own -- an encoder log, a MediaInfo parse
    -- so the switch does not suppress it. Deliberate rather than incidental,
    which is why it is pinned."""
    page = _make_movie_rename_page(
        tmp_path, monkeypatch, file_path=Path("Movie.2024.1080p.BluRay.x264-GRP.mkv")
    )
    page.config.settings.movie.claims.localization = False
    page.context.shared_data.dynamic_data["localization_override"] = "Subbed"

    page.initializePage()

    assert page.localization_combo.currentText() == "Subbed"


def test_a_plugin_localization_override_beats_the_filename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both have something to say, so ordering decides: the pre-fill runs
    first and the plugin's value overwrites it."""
    page = _make_movie_rename_page(
        tmp_path,
        monkeypatch,
        file_path=Path("Movie.2024.DUBBED.1080p.BluRay.x264-GRP.mkv"),
    )
    page.context.shared_data.dynamic_data["localization_override"] = "Subbed"

    page.initializePage()

    assert page.localization_combo.currentText() == "Subbed"


def test_release_group_falls_back_to_the_detected_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _make_movie_rename_page(
        tmp_path,
        monkeypatch,
        file_path=Path("Movie.2024.1080p.WEB-DL.x264-OTHERGROUP.mkv"),
    )
    page.config.settings.general.release_group = ""

    page.initializePage()

    assert page.release_group_entry.text() == "OTHERGROUP"


def test_a_configured_release_group_wins_over_the_detected_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _make_movie_rename_page(
        tmp_path,
        monkeypatch,
        file_path=Path("Movie.2024.1080p.WEB-DL.x264-OTHERGROUP.mkv"),
    )
    page.config.settings.general.release_group = "MYGROUP"

    page.initializePage()

    assert page.release_group_entry.text() == "MYGROUP"


def test_switching_release_group_parsing_off_leaves_the_field_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The switch has to reach output, not just the control. The renderer
    parses no filename of its own, so an undetected source group cannot
    appear anywhere -- which is what makes the empty field honest."""
    page = _make_movie_rename_page(
        tmp_path,
        monkeypatch,
        file_path=Path("Movie.2024.1080p.WEB-DL.x264-OTHERGROUP.mkv"),
    )
    page.config.settings.general.release_group = ""
    page.config.settings.movie.claims.release_group = False

    page.initializePage()

    assert page.release_group_entry.text() == ""
    assert page.backend.override_tokens["release_group"] == ""


def test_clearing_the_field_beats_the_configured_group_tag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """This page is stage 2, so a blank here is a decision -- "this release
    carries no group" -- rather than an absence to fall through from. The
    override is written as "" instead of being popped, which is what stops
    the configured tag taking over."""
    page = _make_movie_rename_page(
        tmp_path,
        monkeypatch,
        file_path=Path("Movie.2024.1080p.WEB-DL.x264-OTHERGROUP.mkv"),
    )
    page.config.settings.general.release_group = "MYGROUP"
    page.initializePage()
    assert page.backend.override_tokens["release_group"] == "MYGROUP"

    page.release_group_entry.setText("")
    page.update_generated_name()

    assert page.backend.override_tokens["release_group"] == ""


@pytest.mark.parametrize(
    "filename",
    [
        "Movie.2024.Directors.Cut.IMAX.REPACK.1080p.BluRay.REMUX.AVC-GRP.mkv",
        "Movie.2024.HYBRID.1080p.AMZN.WEB-DL.DDP5.1.H.264-GRP.mkv",
        "Movie.2024.1080p.x264.mkv",
    ],
)
def test_the_page_prefills_the_same_tokens_core_produces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, filename: str
) -> None:
    """The GUI and a headless run must name a release the same way."""
    page = _make_movie_rename_page(tmp_path, monkeypatch, file_path=Path(filename))

    page.initializePage()

    expected = rename_override_tokens(
        detect_movie_choices(page.context, page.config.settings)
    )
    assert page.backend.override_tokens == expected


def _disc_rename_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, folder_name: str
) -> RenameEncode:
    from nfoforge.core.disc import choose_playlist, detect_disc
    from tests.disc_helpers import make_bluray

    root = make_bluray(
        tmp_path / folder_name, {"00800": [("00001", 0, 7200)]}, {"00001": 9}
    )
    disc = detect_disc(root)
    assert disc is not None
    choose_playlist(disc)
    primary = disc.primary_media_file()
    assert primary is not None
    mediainfo = MediaInfo(
        """<Mediainfo><File>
        <track type="General"><Duration>60000</Duration><File_size>1000</File_size></track>
        <track type="Video"><Format>AVC</Format><Width>1920</Width><Height>1080</Height><Scan_type>Progressive</Scan_type><Frame_rate>23.976</Frame_rate></track>
        <track type="Audio"><Format>PCM</Format><Channel_s>2</Channel_s><Channel_s>2 channels</Channel_s><Language>en</Language></track>
        </File></Mediainfo>"""
    )
    page = _make_movie_rename_page(tmp_path / "config", monkeypatch, primary)
    media_input = page.context.media_input
    media_input.input_path = root
    media_input.discs.append(disc)
    media_input.file_list_mediainfo[primary] = mediainfo
    page.context.media_search.title = "Men at Work"
    page.context.media_search.year = 1990
    return page


def test_a_disc_offers_only_what_describes_a_disc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _disc_rename_page(
        tmp_path, monkeypatch, "Men at Work 1990 1080p GBR Blu-ray AVC LPCM 2.0-Liber8"
    )

    page.initializePage()

    for hidden in (
        page.frame_size_combo,
        page.localization_combo,
        page.service_combo,
        page.remux_checkbox,
        page.hybrid_checkbox,
    ):
        assert hidden.isHidden()
    assert not page.region_combo.isHidden()
    assert not page.distributor_entry.isHidden()
    assert page.region_combo.currentText() == "GBR"
    assert page.output_group_box.title() == "Blu-ray Disc Name"
    assert page.media_label.text() == (
        "Men at Work 1990 1080p GBR Blu-ray AVC LPCM 2.0-Liber8"
    )
    assert page.output_entry.text() == (
        "Men.at.Work.1990.1080p.GBR.Blu-ray.AVC.LPCM.2.0-Liber8"
    )

    page.region_combo.setCurrentText("EUR")
    assert ".EUR.Blu-ray." in page.output_entry.text()
    page.region_combo.setCurrentText("")
    assert page.output_entry.text() == (
        "Men.at.Work.1990.1080p.Blu-ray.AVC.LPCM.2.0-Liber8"
    )


def test_a_file_after_a_disc_gets_its_controls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _disc_rename_page(tmp_path, monkeypatch, "Movie 1990 GBR")
    page.initializePage()

    page.context.media_input.discs.clear()
    page.initializePage()

    assert not page.frame_size_combo.isHidden()
    assert not page.remux_checkbox.isHidden()
    assert page.region_combo.isHidden()
    assert page.output_group_box.title() == "Output"
    assert "region" not in page.backend.override_tokens


def test_skipping_the_rename_keeps_the_file_and_still_advances(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "old.mkv"
    source.write_text("data")
    page = _make_movie_rename_page(tmp_path, monkeypatch, source)
    page.context.media_input.input_path = source
    page.context.media_input.file_list_mediainfo = {source: cast(MediaInfo, object())}
    page.context.media_input.working_dir = tmp_path / "work"
    page._input_ext = ".mkv"
    page.output_entry.setText("Movie.2020")
    page.skip_rename_checkbox.setChecked(True)

    checked: list[list[str]] = []
    monkeypatch.setattr(page, "_quality_validations", lambda: True)
    monkeypatch.setattr(
        "nfoforge.frontend.wizards.rename_encode.confirm_release_names",
        lambda _parent, _config, _context, names: checked.append(list(names)) or True,
    )

    def _no_preview(self: object) -> QDialog.DialogCode:
        raise AssertionError("a skipped rename shows no preview")

    monkeypatch.setattr(
        "nfoforge.frontend.wizards.rename_encode.RenamePreviewDialog.exec", _no_preview
    )

    assert page.validatePage() is True
    assert not page._rename_operation.is_running
    assert source.is_file()
    assert page.context.media_input.file_list == [source]
    # the name rules judge what goes out: the name the file already has
    assert checked == [["old"]]


def test_skip_rename_is_cleared_for_each_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _make_movie_rename_page(tmp_path, monkeypatch)
    page.skip_rename_checkbox.setChecked(True)

    page.initializePage()

    assert not page.skip_rename_checkbox.isChecked()
