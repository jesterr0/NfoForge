from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, replace
from importlib import import_module
import re
import threading
from typing import TYPE_CHECKING, Any

from jinja2 import Environment

from nfoforge.exceptions import PluginError, PluginExecutionError
from nfoforge.plugins.api import (
    PLUGIN_API_VERSION,
    CustomEditionContribution,
    DuplicateCheckRequest,
    FlatFilter,
    InputPreparer,
    MetadataTransformer,
    MetadataTransformRequest,
    PluginAction,
    PluginDefinition,
    PluginOption,
    PluginOptionKind,
    PluginRecord,
    PostUploadRequest,
    PreUploadDecision,
    PreUploadRequest,
    ReleaseNameCheckRequest,
    ReleaseNameIssue,
    ReleaseNameSeverity,
    TokenReplaceRequest,
)
from nfotokens.utils.rename_normalizations import EDITION_INFO

if TYPE_CHECKING:
    from nfoforge.config.config import ConfigManager
    from nfoforge.packages.custom_types import RenameNormalization
    from nfoforge.payloads.media_search import MediaSearchPayload
    from nfoforge.payloads.tracker_search_result import TrackerSearchResult


PLUGIN_ID_PATTERN = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*$")

_REFERENCE = re.compile(
    r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*:[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*"
)
"""`package.module:function`, the form an entry point is written in."""


def resolve_input_preparer(preparer: InputPreparer | str) -> InputPreparer:
    """The function a plugin's `input_preparer` names, imported if a string."""
    resolved: object = preparer
    if isinstance(preparer, str):
        if not _REFERENCE.fullmatch(preparer):
            raise PluginError(
                f"input_preparer {preparer!r} must be written package.module:function"
            )
        module_name, _, attribute = preparer.partition(":")
        try:
            resolved = import_module(module_name)
            for part in attribute.split("."):
                resolved = getattr(resolved, part)
        except Exception as error:
            # the plugin's own module runs here, so anything can come out of it
            raise PluginError(
                f"input_preparer {preparer!r} cannot be loaded: {error}"
            ) from error
    if not callable(resolved):
        raise PluginError("input_preparer must be a function")
    return resolved  # type: ignore[return-value]


def validate_plugin_id(plugin_id: str) -> None:
    """Refuse an ID the registry would refuse, wherever it is first seen.

    Public because installing a plugin has to answer this before anything is
    copied. Left until registration, a badly-formed ID is only reported on the
    next launch, in the discovered-plugins table, with the folder already sat
    in the user's data directory.
    """
    if not PLUGIN_ID_PATTERN.fullmatch(plugin_id):
        raise PluginError(
            "Plugin id must be lowercase and contain only letters, numbers, "
            "dots, underscores, or hyphens"
        )


@dataclass(frozen=True, slots=True)
class PluginLoadIssue:
    """A plugin discovery or loading failure retained for diagnostics."""

    source: str
    reason: str


@dataclass(frozen=True, slots=True)
class PluginReleaseNameIssue:
    """A release-name objection, with the plugin that raised it."""

    plugin_name: str
    issue: ReleaseNameIssue

    @property
    def blocks(self) -> bool:
        return self.issue.severity is ReleaseNameSeverity.BLOCK

    def __str__(self) -> str:
        return f"{self.plugin_name}: {self.issue.message}"


@dataclass(slots=True)
class _TransformOutcome:
    """Mutable holder a transform worker writes and the caller reads after `join`.

    Not frozen: the worker thread populates exactly one of these fields after
    the main thread has already constructed and started reading from it.
    """

    value: MediaSearchPayload | None = None
    error: BaseException | None = None


@dataclass(slots=True)
class _CheckerOutcome:
    """Mutable holder a duplicate-checker worker writes and the caller reads
    after `join`. Not frozen for the same reason as `_TransformOutcome`."""

    value: Sequence[TrackerSearchResult] | None = None
    error: BaseException | None = None


class PluginManager:
    """Validate, register, query, and invoke external plugins."""

    def __init__(self) -> None:
        # lint reason: only used below to read the built-in filter/global
        # names so plugins can't shadow them; nothing is ever rendered
        # through this environment, so autoescape is irrelevant here
        jinja_environment = Environment()  # noqa: S701
        self._records: dict[str, PluginRecord] = {}
        self._jinja2_filters: dict[str, Any] = {}
        self._jinja2_functions: dict[str, Any] = {}
        self._flat_filters: dict[str, FlatFilter] = {}
        self._custom_edition_info: dict[str, RenameNormalization] = {}
        self._custom_cut_names: set[str] = set()
        self._load_issues: list[PluginLoadIssue] = []
        self._reserved_jinja2_filters = frozenset(jinja_environment.filters)
        self._reserved_jinja2_functions = frozenset(jinja_environment.globals) | {
            "nf_shared_data",
            "nf_media_search_payload",
            "nf_media_input_payload",
        }
        self._reserved_flat_filters = frozenset(
            name.casefold()
            for name in (
                "upper",
                "lower",
                "title",
                "swapcase",
                "capitalize",
                "zfill",
                "replace",
                "initial",
                "no_article",
            )
        )
        self._reserved_custom_edition_names = frozenset(
            item.normalized for item in EDITION_INFO
        )

    @property
    def records(self) -> tuple[PluginRecord, ...]:
        return tuple(self._records[key] for key in sorted(self._records))

    @property
    def plugin_ids(self) -> frozenset[str]:
        return frozenset(self._records)

    @property
    def load_issues(self) -> tuple[PluginLoadIssue, ...]:
        return tuple(self._load_issues)

    def clear_load_issues(self) -> None:
        self._load_issues.clear()

    def record_load_issue(self, source: str, reason: str) -> None:
        self._load_issues.append(PluginLoadIssue(source, reason))

    def register(
        self, plugin_id: str, definition: PluginDefinition, source: str
    ) -> PluginRecord:
        self._validate(plugin_id, definition)
        if plugin_id in self._records:
            raise PluginError(f"Duplicate plugin id: '{plugin_id}'")

        self._check_contribution_conflicts(plugin_id, definition)
        record = PluginRecord(plugin_id, definition, source)
        self._records[plugin_id] = record
        self._jinja2_filters.update(definition.jinja2_filters)
        self._jinja2_functions.update(definition.jinja2_functions)
        self._flat_filters.update(definition.flat_filters)
        for contribution in definition.custom_editions:
            self._custom_edition_info[contribution.entry.normalized] = (
                contribution.entry
            )
            if contribution.is_cut:
                self._custom_cut_names.add(contribution.entry.normalized)
        return record

    def get(self, plugin_id: str | None) -> PluginRecord | None:
        if not plugin_id:
            return None
        return self._records.get(plugin_id)

    def definitions_with(self, capability: str) -> tuple[PluginRecord, ...]:
        return tuple(
            record
            for record in self.records
            if getattr(record.definition, capability, None) is not None
        )

    def jinja2_filters(self, *, enabled: bool) -> dict[str, Any]:
        return dict(self._jinja2_filters) if enabled else {}

    def jinja2_functions(self, *, enabled: bool) -> dict[str, Any]:
        return dict(self._jinja2_functions) if enabled else {}

    def flat_filters(self, *, enabled: bool) -> dict[str, FlatFilter]:
        return dict(self._flat_filters) if enabled else {}

    def custom_edition_info(self, *, enabled: bool) -> tuple[RenameNormalization, ...]:
        return tuple(self._custom_edition_info.values()) if enabled else ()

    def custom_cut_names(self, *, enabled: bool) -> frozenset[str]:
        return frozenset(self._custom_cut_names) if enabled else frozenset()

    def replace_tokens(self, plugin_id: str, request: TokenReplaceRequest) -> str:
        record = self._require_capability(plugin_id, "token_replacer")
        replacer = record.definition.token_replacer
        # type-narrowing only: `_require_capability` already raised PluginError
        # above if this attribute were None, so the condition can't be false here
        assert replacer is not None  # noqa: S101
        try:
            result = replacer(request)
        except Exception as error:
            raise PluginExecutionError(plugin_id, "token_replacer", error) from error
        if result is not None and not isinstance(result, str):
            raise PluginExecutionError(
                plugin_id,
                "token_replacer",
                TypeError("token replacer must return str or None"),
            )
        return result if result is not None else request.text

    def run_action(self, plugin_id: str, name: str, config: ConfigManager) -> str:
        """Run one of the plugin's `actions`; what it did, in its own words."""
        record = self.get(plugin_id)
        actions = record.definition.actions if record else ()
        action = next((one for one in actions if one.name == name), None)
        if action is None:
            raise PluginError(f"The plugin {plugin_id!r} has no action {name!r}")
        try:
            return str(action.run(config) or "Done.")
        except Exception as error:
            raise PluginExecutionError(plugin_id, name, error) from error

    def run_pre_upload(
        self, plugin_id: str, request: PreUploadRequest
    ) -> PreUploadDecision:
        record = self._require_capability(plugin_id, "pre_upload")
        processor = record.definition.pre_upload
        # type-narrowing only: `_require_capability` already raised PluginError
        # above if this attribute were None, so the condition can't be false here
        assert processor is not None  # noqa: S101
        try:
            result = processor(request)
        except Exception as error:
            raise PluginExecutionError(plugin_id, "pre_upload", error) from error
        if not isinstance(result, PreUploadDecision):
            raise PluginExecutionError(
                plugin_id,
                "pre_upload",
                TypeError("pre-upload processor must return PreUploadDecision"),
            )
        return result

    def run_post_upload(self, plugin_id: str, request: PostUploadRequest) -> None:
        record = self._require_capability(plugin_id, "post_upload")
        processor = record.definition.post_upload
        # type-narrowing only: `_require_capability` already raised PluginError
        # above if this attribute were None, so the condition can't be false here
        assert processor is not None  # noqa: S101
        try:
            processor(request)
        except Exception as error:
            raise PluginExecutionError(plugin_id, "post_upload", error) from error

    def run_duplicate_checker(
        self, plugin_id: str, request: DuplicateCheckRequest
    ) -> Sequence[TrackerSearchResult]:
        """Run a duplicate-checker plugin on a bounded daemon thread.

        Uses the same timeout-safety technique as `_run_transformer_with_timeout`
        (see its docstring): the caller (`ProcessBackEnd._run_duplicate_checker_plugin`)
        awaits this synchronous, bounded call via `asyncio.to_thread`, which is only
        safe because this method itself never blocks longer than `request.timeout` --
        a plain `asyncio.to_thread` around an unbounded call would use the default
        non-daemon `ThreadPoolExecutor` and could block interpreter exit on a hung
        plugin.
        """
        record = self._require_capability(plugin_id, "duplicate_checker")
        checker = record.definition.duplicate_checker
        # type-narrowing only: `_require_capability` already raised PluginError
        # above if this attribute were None, so the condition can't be false here
        assert checker is not None  # noqa: S101
        outcome = _CheckerOutcome()

        def _run() -> None:
            try:
                outcome.value = checker(request)
            except BaseException as error:
                outcome.error = error

        worker = threading.Thread(
            target=_run,
            name=f"plugin-dupecheck-{plugin_id}",
            daemon=True,
        )
        worker.start()
        worker.join(request.timeout)
        if worker.is_alive():
            raise PluginExecutionError(
                plugin_id,
                "duplicate_checker",
                TimeoutError(f"timed out after {request.timeout}s and was abandoned"),
            )
        if outcome.error is not None:
            raise PluginExecutionError(
                plugin_id, "duplicate_checker", outcome.error
            ) from outcome.error
        if (
            outcome.value is None
            or not isinstance(outcome.value, Sequence)
            or isinstance(outcome.value, str | bytes)
        ):
            raise PluginExecutionError(
                plugin_id,
                "duplicate_checker",
                TypeError(
                    "duplicate checker must return a sequence of TrackerSearchResult"
                ),
            )
        return outcome.value

    def run_release_name_checks(
        self, request: ReleaseNameCheckRequest
    ) -> list[PluginReleaseNameIssue]:
        """Every plugin's objections to the release's names.

        All checks run, not one chosen in Settings: each is a rule of its
        own, and a release has to pass every rule. A check that crashes or
        answers in the wrong shape blocks: a rule that could not be applied
        has not been passed.
        """
        issues: list[PluginReleaseNameIssue] = []
        for record in self.definitions_with("release_name_check"):
            name = record.definition.display_name
            checker = record.definition.release_name_check
            # type-narrowing only: `definitions_with` returned just the
            # records that provide one
            assert checker is not None  # noqa: S101
            try:
                result = checker(request)
            except Exception as error:
                issues.append(
                    PluginReleaseNameIssue(
                        name,
                        ReleaseNameIssue(
                            f"its name check failed, so the name cannot be "
                            f"approved ({type(error).__name__}: {error})"
                        ),
                    )
                )
                continue
            if (
                not isinstance(result, Sequence)
                or isinstance(result, str | bytes)
                or not all(isinstance(item, ReleaseNameIssue) for item in result)
            ):
                issues.append(
                    PluginReleaseNameIssue(
                        name,
                        ReleaseNameIssue(
                            "its name check must return a sequence of "
                            "ReleaseNameIssue, so the name cannot be approved"
                        ),
                    )
                )
                continue
            issues.extend(PluginReleaseNameIssue(name, item) for item in result)
        return issues

    def transform_metadata(
        self, plugin_id: str, request: MetadataTransformRequest
    ) -> MediaSearchPayload:
        """Run a transformer against an isolated copy and commit only valid output."""

        from nfoforge.payloads.media_search import MediaSearchPayload

        record = self._require_capability(plugin_id, "metadata_transformer")
        transformer = record.definition.metadata_transformer
        # type-narrowing only: `_require_capability` already raised PluginError
        # above if this attribute were None, so the condition can't be false here
        assert transformer is not None  # noqa: S101
        isolated_payload = deepcopy(request.payload)
        isolated_request = MetadataTransformRequest(
            config=request.config,
            context=replace(request.context, media_search=isolated_payload),
            payload=isolated_payload,
            timeout=request.timeout,
        )
        result = self._run_transformer_with_timeout(
            plugin_id, transformer, isolated_request, request.timeout
        )
        if result is None:
            return request.payload
        if not isinstance(result, MediaSearchPayload):
            raise PluginExecutionError(
                plugin_id,
                "metadata_transformer",
                TypeError(
                    "metadata transformer must return MediaSearchPayload or None"
                ),
            )
        try:
            result.validate()
            return deepcopy(result)
        except Exception as error:
            raise PluginExecutionError(
                plugin_id, "metadata_transformer", error
            ) from error

    @staticmethod
    def _run_transformer_with_timeout(
        plugin_id: str,
        transformer: MetadataTransformer,
        isolated_request: MetadataTransformRequest,
        timeout: int,
    ) -> MediaSearchPayload | None:
        """Run `transformer` on a background thread and enforce `timeout`.

        A transformer's worker thread cannot be forcibly killed, so a hung
        transformer is abandoned rather than awaited: the worker keeps running
        as a daemon thread, which does not block interpreter exit (unlike a
        `ThreadPoolExecutor` worker, which is non-daemon and would be joined by
        an `atexit` handler at shutdown).

        Abandoning it is safe only for `isolated_request.payload` and
        `isolated_request.context.media_search`: both wrap a deep copy, so a
        write to either from the abandoned thread after this function returns
        can never reach canonical state. `isolated_request.config` is *not*
        isolated -- it is the live `ConfigManager` shared with the UI thread,
        by reference (deep-copying it is not viable; it owns the plugin
        manager and the live settings tree). Transformers must already treat
        `config` as read-only (see `docs/view/plugins/metadata-transformers.md`);
        a transformer that writes to `config` and then hangs can race the UI
        thread for as long as it keeps running, and this timeout provides no
        protection against that.
        """

        outcome = _TransformOutcome()

        def _run() -> None:
            try:
                outcome.value = transformer(isolated_request)
            except BaseException as error:
                # Catch BaseException, not Exception: a transformer calling
                # sys.exit() raises SystemExit, which Exception does not
                # catch. Left uncaught, the thread would die silently,
                # outcome would stay empty, and the caller would read that
                # as "the transformer chose not to change anything" instead
                # of a crash. KeyboardInterrupt cannot be delivered to a
                # non-main thread, so catching BaseException here does not
                # carry the usual risk of swallowing an interactive
                # interrupt.
                outcome.error = error

        worker = threading.Thread(
            target=_run,
            name=f"plugin-transform-{plugin_id}",
            daemon=True,
        )
        worker.start()
        worker.join(timeout)
        if worker.is_alive():
            raise PluginExecutionError(
                plugin_id,
                "metadata_transformer",
                TimeoutError(f"timed out after {timeout}s and was abandoned"),
            )
        if outcome.error is not None:
            raise PluginExecutionError(
                plugin_id, "metadata_transformer", outcome.error
            ) from outcome.error
        return outcome.value

    def _require_capability(self, plugin_id: str, capability: str) -> PluginRecord:
        record = self.get(plugin_id)
        if record is None:
            raise PluginError(f"Plugin '{plugin_id}' is not available")
        if getattr(record.definition, capability, None) is None:
            raise PluginError(f"Plugin '{plugin_id}' does not provide '{capability}'")
        return record

    @staticmethod
    def _validate(plugin_id: str, definition: PluginDefinition) -> None:
        validate_plugin_id(plugin_id)
        if not isinstance(definition, PluginDefinition):
            raise PluginError("Plugin export must be a PluginDefinition")
        if not definition.display_name.strip():
            raise PluginError("Plugin display_name cannot be empty")
        if not definition.version.strip():
            raise PluginError("Plugin version cannot be empty")
        if definition.api_version != PLUGIN_API_VERSION:
            raise PluginError(
                f"Unsupported plugin API version {definition.api_version}; "
                f"NfoForge requires {PLUGIN_API_VERSION}"
            )

        capabilities = (
            definition.input_preparer,
            definition.token_replacer,
            definition.pre_upload,
            definition.post_upload,
            definition.metadata_transformer,
            definition.image_host_uploader,
            definition.duplicate_checker,
            definition.release_name_check,
            definition.jinja2_filters,
            definition.jinja2_functions,
            definition.flat_filters,
            definition.custom_editions,
        )
        if not any(capabilities):
            raise PluginError("Plugin must provide at least one capability")

        if isinstance(definition.input_preparer, str):
            # checked for shape only: it is imported when a run needs it
            if not _REFERENCE.fullmatch(definition.input_preparer):
                raise PluginError(
                    "input_preparer must be a function or a "
                    "'package.module:function' reference, got "
                    f"{definition.input_preparer!r}"
                )
        elif definition.input_preparer is not None and not callable(
            definition.input_preparer
        ):
            raise PluginError("input_preparer must be a function")

        PluginManager._validate_input_options(definition)
        PluginManager._validate_actions(definition)

        if definition.image_host_uploader is not None:
            from nfoforge.backend.image_host_uploading.base_image_host import (
                BaseImageHostUploader,
            )

            if not isinstance(definition.image_host_uploader, BaseImageHostUploader):
                raise PluginError(
                    "image_host_uploader must be a BaseImageHostUploader instance"
                )

        if not isinstance(definition.custom_editions, Sequence) or isinstance(
            definition.custom_editions, str | bytes
        ):
            raise PluginError("custom_editions must be a sequence")
        for contribution in definition.custom_editions:
            if not isinstance(contribution, CustomEditionContribution):
                raise PluginError(
                    "custom_editions entries must be CustomEditionContribution"
                )
            if not contribution.entry.normalized.strip():
                raise PluginError("custom_editions entry.normalized cannot be empty")
            if not contribution.entry.re_gex or not all(
                isinstance(pattern, str) and pattern.strip()
                for pattern in contribution.entry.re_gex
            ):
                raise PluginError(
                    "custom_editions entry.re_gex must be a non-empty sequence "
                    "of non-empty strings"
                )

        for name in (
            "token_replacer",
            "pre_upload",
            "post_upload",
            "metadata_transformer",
            "duplicate_checker",
            "release_name_check",
        ):
            value = getattr(definition, name)
            if value is not None and not callable(value):
                raise PluginError(f"{name} must be callable")

        for name in ("jinja2_filters", "jinja2_functions", "flat_filters"):
            mapping = getattr(definition, name)
            if not isinstance(mapping, Mapping):
                raise PluginError(f"{name} must be a mapping")
            if not all(
                isinstance(key, str) and key.strip() and callable(value)
                for key, value in mapping.items()
            ):
                raise PluginError(
                    f"{name} must contain non-empty string names and callables"
                )

    @staticmethod
    def _validate_input_options(definition: PluginDefinition) -> None:
        options = definition.input_options
        if not isinstance(options, Sequence) or isinstance(options, str | bytes):
            raise PluginError("input_options must be a sequence")
        if options and definition.input_preparer is None:
            raise PluginError("input_options needs an input_preparer to read them")
        seen: set[str] = set()
        for option in options:
            if not isinstance(option, PluginOption) or not isinstance(
                option.kind, PluginOptionKind
            ):
                raise PluginError("input_options entries must be PluginOption")
            # given as NAME=VALUE on the command line
            if not re.fullmatch(r"[^\s=]+", option.name):
                raise PluginError(
                    f"input_options name {option.name!r} must not be empty or "
                    "contain spaces or '='"
                )
            if not option.label.strip():
                raise PluginError(f"input_options {option.name!r} needs a label")
            if option.name in seen:
                raise PluginError(f"input_options lists {option.name!r} twice")
            seen.add(option.name)

    @staticmethod
    def _validate_actions(definition: PluginDefinition) -> None:
        actions = definition.actions
        if not isinstance(actions, Sequence) or isinstance(actions, str | bytes):
            raise PluginError("actions must be a sequence")
        seen: set[str] = set()
        for action in actions:
            if not isinstance(action, PluginAction) or not callable(action.run):
                raise PluginError("actions entries must be PluginAction")
            # part of an address
            if not re.fullmatch(r"[a-z0-9_-]+", action.name):
                raise PluginError(
                    f"actions name {action.name!r} must be lowercase letters, "
                    "digits, '-' and '_'"
                )
            if not action.label.strip():
                raise PluginError(f"actions {action.name!r} needs a label")
            if action.name in seen:
                raise PluginError(f"actions lists {action.name!r} twice")
            seen.add(action.name)

    def _check_contribution_conflicts(
        self, plugin_id: str, definition: PluginDefinition
    ) -> None:
        groups = (
            (
                "Jinja2 filter",
                definition.jinja2_filters,
                set(self._jinja2_filters) | self._reserved_jinja2_filters,
            ),
            (
                "Jinja2 function",
                definition.jinja2_functions,
                set(self._jinja2_functions) | self._reserved_jinja2_functions,
            ),
            (
                "flat filter",
                definition.flat_filters,
                set(self._flat_filters) | self._reserved_flat_filters,
            ),
            (
                "custom edition",
                {
                    contribution.entry.normalized: None
                    for contribution in definition.custom_editions
                },
                set(self._custom_edition_info) | self._reserved_custom_edition_names,
            ),
        )
        for label, incoming, existing in groups:
            if label == "flat filter":
                existing_normalized = {name.casefold() for name in existing}
                duplicates = sorted(
                    name for name in incoming if name.casefold() in existing_normalized
                )
            else:
                duplicates = sorted(set(incoming) & set(existing))
            if duplicates:
                raise PluginError(
                    f"Plugin '{plugin_id}' duplicates {label} name(s): "
                    f"{', '.join(duplicates)}"
                )
