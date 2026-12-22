# The desktop app, and what nothing else uses

Everything here is for the Qt app or for nothing at all. The web UI, the command line and the Docker image run without this folder.

- `nfoforge_desktop/`: the app. Beside its windows it has what only it uses: the job queue, moving the data folder, and exporting, importing and copying in configurations (`transfer.py`, `profiles.py`). The web UI has no counterpart to those yet.
- `assets/`: its fonts and pictures.
- `tests/`: its tests, run with the rest.
- `unused/`: pictures, sample data and small scripts nothing refers to.

Its pages in the docs are in `docs/desktop/`.

Plugins still import it by its old name, `nfoforge.frontend` (`nfoforge/_moved.py`).

## To delete it

1. Delete `desktop/` and `docs/desktop/`.
2. `pyproject.toml`: the `gui` extra and where `dev` and `build` name it, `nfoforge-gui`, and every line with `desktop`.
3. `build.py`: the first of its two bundles, `QT_MODULES`, `PLUGIN_API_MODULES` and `run_doc_stuff`. `release.yml`: the packages named only `NfoForge-` and the version, and the Qt libraries. `ci.yml`: the Qt libraries and the `without-qt` job.
4. `nfoforge/launcher.py`: `gui` and `GUI_MISSING`. `nfoforge/_moved.py`: `DESKTOP` and `MOVED_TO_DESKTOP`. `nfoforge/plugins/api.py` and `manager.py`: wizard pages, which are Qt.
5. `mkdocs.yml`: the Desktop App section, and the links to it that `mkdocs build --strict` then names.
6. The functions below. `uv lock` and the tests last.

## Left where it is, used only from here

Small parts of modules the rest does use.

| Module | Only the desktop app uses |
| --- | --- |
| `backend/template_selector.py` | `create_template`, `save_template`, `delete_template` |
| `backend/process.py`, `backend/media_search.py` | `needs_local_images`; `update_api_key` |
| `backend/trackers/media_support.py`, `backend/jobs/models.py` | `unsupported_trackers`; `matches_profile` |
| `backend/utils/` | `find_largest_file_in_directory` and `open_explorer` in `file_utilities.py`; `build_diff`, `infer_title`, `cleanable_size` |
| `config/` | `save_as`, `replace_profile_with_default`, `unavailable_screenshot_dependency`, `write_data_location`; `SUPPORTED_TVR_FORMATS` and the two setters in `tv_tokens.py` |
| `core/` | `fuzzy_match_file`, `title_disagreements`, `job_profile_problems`, `blocks_upload`, `check_dupes_blocking` |
| `enums/`, `exceptions/`, `payloads/`, `utils/`, `logger/` | `UploadProcessMode`, `MediaFileNotFoundError`, `has_basic_data`, `read_member`, `blank_credentials`, `set_log_level` |
| `nfotokens` | `episode_spec_text`, `episode_designator`, `build_unknown_token_pattern` |

Used by nothing but, for some, a test: `run_ffmpeg_command` (`backend/images.py`), `_extract_image_urls` (`passthepopcorn.py`), `read_playlist` (`core/disc/mpls.py`), `CallbackSink` and `CollectingSink` (`core/workflow/events.py`), `choose_result` (`core/metadata/resolve.py`), `answer_for` (`core/screenshots/review.py`), `instance_for` (`config/models.py`), `dump_debug_data` (logger), `DependencyNotFoundError`, `EXAMPLE_FOLDER_NAME`.
