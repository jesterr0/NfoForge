# Plugin System

NfoForge plugins are trusted Python code loaded into the application process. Install only plugins whose source and author you trust. Enabled plugins are loaded once at startup; changing the enabled setting prompts you to restart NfoForge, and a restart is still required afterward for a new or changed plugin to actually be picked up.

## Installing a plugin

Install, update and remove plugins in the web UI's [**Settings → Plugins**](repositories.md#in-the-web-ui) or with [`nfoforge plugins`](../cli/command-line.md), from a ZIP or a [plugin repository](repositories.md).

Before anything is copied, NfoForge checks that the archive holds one `nfoforge-plugin.toml`, that the manifest is valid, and that the module it names is actually there. It then shows what it found and asks. **The plugin is never imported during any of this**: a plugin is trusted code that runs inside NfoForge, and nothing runs it before you have said yes.

### Updating a plugin

Installing a plugin whose ID is already there is an **update**. The copy you have is moved into `old_plugins` inside your plugins folder, timestamped, so an update that turns out worse than what it replaced can be put back by hand. Archived copies sit a level too deep for NfoForge to load, so they are kept without being seen.

Two clashes cannot be resolved by replacing and are refused outright:

- An ID that **ships with NfoForge**. A release's own example cannot be replaced; your copy would register first and the example would be reported as broken on every launch.
- A **module name** another installed plugin declares. The loader resolves a module by name and refuses a second one from a different location, so the two cannot coexist whichever is installed second. Plugins built from the same example start out sharing the example's module name, which makes this the likelier clash of the two -- and left to startup it reads as an install that silently did nothing.

An archive is accepted whether the manifest sits at its root or inside a single wrapping folder, which is the shape a downloaded repository unpacks into. Disposable development content -- virtual environments, `.git`, bytecode, build and coverage output -- is left behind; source, tests, documentation and resources come across.

A newly installed plugin is on disk but inert. Plugins are imported once, at startup, so **NfoForge has to be restarted** before it is available, and external plugins have to be enabled.

Copying a folder in by hand still works and is described below.

## Local plugins

Place each plugin repository directly inside the `plugins` folder of [your NfoForge data folder](../getting-started/upgrading.md#where-your-data-lives-now) and add `nfoforge-plugin.toml` at the repository root:

```toml
schema_version = 1
id = "example.my-plugin"
module = "plugin_my_plugin"
object = "plugin" # optional; this is the default
name = "My Plugin" # these three are optional too
version = "1.0.0"
api_version = 3
```

`name`, `version` and `api_version` are shown before the plugin is installed, when nothing of it has run yet, and are needed to [publish it](repositories.md#publishing-your-own).

Directories without this manifest are not considered plugin candidates.

The ID is the permanent configuration identity and must be lowercase. It may contain numbers, dots, underscores, and hyphens. `module` must be one top-level Python module or package name inside that plugin's repository. It may resolve to a normal Python package or a compiled package with `__init__.pyd`; compiled plugins must target the same Python version and platform as NfoForge.

NfoForge loads that module directly from the repository without adding the repository to Python's global import path. Code inside a plugin package should use relative imports for its own modules, such as `from .client import MetadataClient`.

The module exports one typed definition:

```python
from nfoforge.plugins.api import PluginDefinition

plugin = PluginDefinition(
    display_name="My Plugin",
    version="1.0.0",
    token_replacer=replace_tokens,
)
```

Plugin code should import its public contracts from `nfoforge.plugins.api`. Assigning a function with the wrong signature to `PluginDefinition` is reported by BasedPyright without requiring NfoForge to inspect annotations at runtime.

The current runtime contract is plugin API version 3, and a plugin made for another one is not loaded. Version 2 replaced the live `ProcessingContext` previously exposed to metadata transformers with the isolated `MetadataTransformContext` snapshot documented under Metadata Transformers.

## Working from a checkout

Plugins load from your data folder, not from wherever you keep the source. Without help that makes the development loop "edit, copy into the data folder, restart", and the copy is a snapshot: the moment you forget to make it, you are testing the previous version.

`NFOFORGE_DEV_PLUGINS` points NfoForge at a different plugins folder. Set it to a folder of checkouts -- the same shape as the plugins folder it stands in for, one directory per plugin -- and everything in it loads in place:

```powershell
$env:NFOFORGE_DEV_PLUGINS = "D:\src\nfoforge-plugins"
uv run nfoforge serve --open
```

```
D:\src\nfoforge-plugins\
    my-plugin\            <- a checkout, with nfoforge-plugin.toml at its root
    another-plugin\       <- and another, worked on at the same time
```

Name more than one folder by separating them with your platform's path separator, the same way `PATH` does: `;` on Windows, `:` elsewhere. They are read in the order written, so if two of them hold the same plugin the first one wins.

**It replaces your plugins folder rather than adding to it.** While the variable is set, the folder in your data directory is not read at all. That is deliberate: it makes a development run the same arrangement a real installation has, rather than a fourth thing that exists nowhere else, and it means a plugin can never be quietly picked up from a copy you had forgotten was installed. Everything below that point -- load order against the shipped examples, ID collisions, the status table -- behaves exactly as it does in production.

Two mistakes are reported rather than passed over, in **Settings -> Plugins**, because the path was typed on purpose and it has taken the real folder out of the run:

- naming a path that does not exist, or a folder with no plugins in it
- naming **a plugin** where a folder _of_ plugins belongs -- that is, a directory with `nfoforge-plugin.toml` at its own root. NfoForge recognises this one and tells you to name the folder containing it.

A restart is still required. Plugins are imported once, at startup; nothing here reloads them while NfoForge is running.

Released builds ignore the variable. A plugin is trusted Python executed inside NfoForge's process, so an environment variable must not be able to decide what a release imports. It is honoured when running from source only, which is the same rule `NFOFORGE_DATA_DIR` follows.

## Installed packages

A Python distribution may expose the same `PluginDefinition` through the `nfoforge.plugins` entry-point group. The entry-point name is its stable ID:

```toml
[project.entry-points."nfoforge.plugins"]
"example.my-plugin" = "plugin_my_plugin:plugin"
```

Local repositories remain the recommended installation method for packaged NfoForge builds.

### ID collision precedence

Local plugin directories are loaded before installed entry points. If a local plugin and an entry point share the same ID, the local plugin registers first and wins; the entry point's registration then fails with a duplicate-ID error and is reported as a load failure rather than applied silently. This is deliberate: local plugins are the recommended installation method, so an installed package can never silently shadow one.

The full order is your plugins folder, then the examples shipped with the release, then installed entry points. `NFOFORGE_DEV_PLUGINS` substitutes for the first of those rather than adding a fourth, so none of this changes while it is set -- only where the first group is read from.

## Capabilities and failures

Input preparers, token replacers, pre-upload processors, post-upload processors, metadata transformers, image host uploaders, and duplicate checkers are single-select capabilities. Jinja filters/functions, flat token filters, custom edition/cut contributions, and release-name checks from every valid plugin are combined while external plugins are enabled.

### Input preparers

An input preparer reads the input in place of the built-in way, when the profile picks the plugin as its **Input** plugin. Name it as a string, `"package.module:function"`; it is imported only when a run needs it:

```python
plugin = PluginDefinition(
    display_name="My Plugin",
    version="1.0.0",
    input_preparer="my_plugin.headless:prepare_input",
)
```

It is called once per run with an `InputPrepareRequest`, and fills `request.context.media_input`: `input_path`, `file_list`, `working_dir`, and where it has them, `comparison_pair`, `series_episode_map` and its own `context.shared_data.dynamic_data`. Files it leaves out of `file_list_mediainfo` are read for it afterwards. `request.path` is the path the run was given, and `request.plugin_options` holds the user's `--plugin-opt KEY=VALUE` settings (and a preset's `plugin_options`).

#### Input options

List the `plugin_options` the preparer reads in `input_options`, and the web UI's Upload page offers a field for each:

```python
from nfoforge.plugins.api import PluginDefinition, PluginOption, PluginOptionKind

plugin = PluginDefinition(
    display_name="My Plugin",
    version="1.0.0",
    input_preparer="my_plugin.headless:prepare_input",
    input_options=(
        PluginOption(
            "encodes_dir", "Encodes folder", PluginOptionKind.FOLDER, "Where the encodes are."
        ),
        PluginOption("recursive", "Search subfolders too", PluginOptionKind.FLAG),
    ),
)
```

The kinds are `TEXT`, `FILE` and `FOLDER` (picked on the server), and `FLAG`, which is given as `yes` or not at all. Every option is optional and arrives as text, as `--plugin-opt` gives it; ask for what the preparer cannot do without. `input_options` was added after NfoForge 2.0.1 without a new API version: an older NfoForge does not know it, so a plugin that uses it needs a newer one.

#### Actions

For what belongs to no release, such as signing out, give the plugin buttons with `actions`. They are on its row in **Settings → Plugins**. `run` gets the profile's `ConfigManager` and returns a sentence saying what it did; an error it raises is shown as the reason it failed. With `confirm`, that question is asked first.

```python
from nfoforge.plugins.api import PluginAction, PluginDefinition

plugin = PluginDefinition(
    display_name="My Plugin",
    version="1.0.0",
    actions=(PluginAction("sign-out", "Sign out", sign_out, confirm="Forget the token?"),),
)
```

`actions` was added after NfoForge 2.0.1 without a new API version, as `input_options` was.

#### Questions

Everything it needs from a person goes through `request.ask`, as a `Decision` of kind `PLUGIN` that names its shape:

```python
from nfoforge.core.workflow.decisions import (
    Decision, DecisionKind, DecisionShape, plugin_subject,
)
from nfoforge.plugins.api import InputPrepareRequest, PluginInputError


def prepare_input(request: InputPrepareRequest) -> None:
    versions = find_versions(request.path)
    if not versions:
        raise PluginInputError(f"No release found in {request.path}")
    version = versions[0]
    if len(versions) > 1:
        version = request.ask(
            Decision(
                DecisionKind.PLUGIN,
                "Several versions are here. Which one is the release?",
                subject=plugin_subject("my-plugin", "version"),
                shape=DecisionShape.CHOICE,
                options=tuple(versions),
                hint="pass --answer plugin:my-plugin:version=NAME",
            )
        )
    ...
```

| Shape | Answer `ask` returns | What the decision gives |
| --- | --- | --- |
| `CONFIRM` | `bool` | `context["files"]`: lines to list above it; `context["pairs"]`: encodes to show beside their sources (below) |
| `CHOICE` | one of `options` | labels in `context["labels"]`; text the web UI shows over an option, such as a full path, in `context["titles"]` |
| `MULTI` | list of `options` | `context["labels"]` and `["titles"]` as for `CHOICE`, `context["minimum"]`, `["maximum"]` |
| `TEXT` | `str`, or `int` with `context["numeric"]`; `None` if `context["optional"]` and empty | for a path, `context["path"]`: `"file"`, `"folder"` or `"any"`, which gives the web UI's question a file browser, and `context["start"]`: the folder it opens in |
| `FIELDS` | `dict` of field name to `str` | `context["fields"]`: a list of `Field(...).to_dict()` (`nfoforge.core.workflow.answers`); a `FieldKind.SECRET` field is never shown or saved |
| `MAPPING` | `dict` of row to one of `options` (or `None` if `context["optional"]`) | `context["rows"]`, labels in `context["row_labels"]` |

A `CONFIRM` can show what the preparer matched, for a person to check before anything moves. Give `context["pairs"]`, a list with a `dict` per encode, and the web UI draws each encode beside its source, with its checks folded into one mark that shows them on hover. Every key is optional:

| Key | What it holds |
| --- | --- |
| `title` | a short name, such as `S01E03` |
| `source`, `encode` | the two file names |
| `source_path`, `encode_path` | where the two files are; with both, frames of the two can be compared. The page is never told them |
| `lengths` | both lengths in seconds, source first; drawn as bars |
| `facts` | a list of `label`, `source`, `encode` and `match`: `False` marks a difference, `None` says the two need not agree |
| `problems` | why the two may not belong together, a sentence each |
| `notes` | anything else worth a line |
| `checks` | a list of `group`, `name`, `state` (`"pass"`, `"warn"` or `"fail"`) and `message` |
| `fix` | how to pick another source: `id`, the question that takes its path, `path`, the one it has now, and `given`, whether a person picked that |

`context["move"]` says what a yes does to the files: the `folder` they go to, how many `files`, their `bytes`, the `free` bytes there, and `copies`, `True` when it is another drive. With no `files` they are there already.

Give the same list to `request.show_pairs(pairs)` too, before the checks can fail. The release's page then shows it beside a failure and keeps it once the question is answered. Call it again when the files have moved.

`request.offer(decision)` returns the answer to a question the preparer gets by without, or `None`. It never asks. A `fix` needs it: offer a `TEXT` question with that `id`, `context["optional"]` and, in `context["reopens"]`, the ids of the questions a new source makes outdated, which are then asked again. On the command line it is answered with `--answer`. `offer` and `show_pairs` were added after NfoForge 2.0.1, so use `getattr(request, "offer", None)` in a plugin that should work with an older one.

Read files with `read_media_info(path)` from `nfoforge.plugins.api`, never with `MediaInfo.parse`: two reads at the same time can get each other's output, and NfoForge only keeps its own apart. It remembers what a file said until its size or modification time changes, also after it was moved, so a preparer that runs again after an answer, or after NfoForge was restarted, does not wait for a slow share again. A file that cannot be read is tried twice more before it raises. `read_media_info_ahead(paths, on_read)` reads several first; `on_read(done, total)` is for the progress. Both were added after NfoForge 2.0.1.

Use plain values only: a saved job keeps them as JSON. The terminal shows `context["files"]`, so give a short form there too. An older NfoForge ignores `pairs`.

Every interface -- the terminal prompt, `--answer`, `jobs answer` -- holds the answer to its shape before `ask` returns it. When nobody can answer (a safe or unattended run), `ask` raises to stop the run: let it through, never catch it. A stopped run is resumed by calling the preparer again from the start, with every answer given so far, so ask every question before moving or writing any file. The question's id, `plugin:` and its subject, must come out the same on every call, or the resumed run cannot find its answer.

Raise `PluginInputError` with a message when the input cannot be used; the run fails with it. Report through `request.log`, `request.warn` and `request.progress`.

### Post-upload processors

A post-upload processor runs once per tracker, after that tracker's upload and torrent- client injection have both finished (or failed). Unlike a pre-upload processor, it makes no decision -- the tracker's work is already done -- so it receives a `PostUploadRequest` and returns nothing.

`PostUploadRequest.outcome` is one of four `PostUploadOutcome` values:

- `SUCCESS` -- the upload succeeded and injection succeeded, or injection was not needed
- `UPLOAD_FAILED` -- the upload itself failed
- `INJECTION_FAILED` -- the upload succeeded but torrent-client injection failed
- `SKIPPED` -- a pre-upload plugin returned `PreUploadDecision.SKIP` for this tracker

`PostUploadRequest.error` carries a scrubbed failure message for `UPLOAD_FAILED` and `INJECTION_FAILED`, and is `None` otherwise.

The hook does not fire when a tracker is simply disabled in Settings, and does not fire for a user-chosen mid-retry skip (declining a retry prompt after an automatic-retry budget is exhausted) -- `SKIPPED` is reserved for a pre-upload plugin's own decision.

A post-upload processor that raises is logged and otherwise ignored: the tracker's already-reported status is never changed by a broken notifier.

### Image host uploaders

An image host uploader plugin contributes a custom upload destination for screenshots, without waiting on a built-in host to be added to NfoForge. Set `image_host_uploader` on `PluginDefinition` to an instance of `BaseImageHostUploader` (`nfoforge.backend.image_host_uploading.base_image_host`) -- the same abstract base every built-in host implements:

```python
from nfoforge.backend.image_host_uploading.base_image_host import (
    BaseImageHostUploader,
    ImageUploadRequest,
)
from nfoforge.packages.custom_types import ImageUploadData

class MyHostUploader(BaseImageHostUploader):
    async def upload(
        self, request: ImageUploadRequest
    ) -> dict[int, ImageUploadData]:
        ...

plugin = PluginDefinition(
    display_name="My Image Host",
    version="1.0.0",
    image_host_uploader=MyHostUploader(),
)
```

Unlike built-in hosts, a plugin-provided host has no entry in **Settings -> Image Hosts** -- there is nothing there to enable, and no base URL or API key for NfoForge to store, since the plugin manages its own credentials and configuration. Its availability is entirely governed by the **Settings -> Plugins** selection: once configured there (and external plugins are enabled), it appears as **Plugin** in a tracker's image host choice, the same way every other host does.

### Duplicate checkers

A duplicate checker runs once per tracker, during the duplicate check -- before tracker titles, NFOs, or torrents exist, and before any upload happens. It supplements NfoForge's built-in per-tracker duplicate search (e.g. with a private cross-tracker database) rather than replacing or gating it: nothing today auto-skips a tracker because a duplicate was found, and this capability does not change that. Set `duplicate_checker` on `PluginDefinition` to a callable receiving a `DuplicateCheckRequest` (`config`, `tracker`, `media_input`, `media_search`, `timeout`) and returning a sequence of `TrackerSearchResult` -- always a sequence, never a bare string; a plugin that fails should raise, not return an error value.

Results are only merged into a tracker's dupe log when the built-in check for that tracker _succeeded_ (including "succeeded with zero hits"); if the built-in check itself failed (missing credentials, network error, an unsupported series tracker) the plugin's contribution for that tracker is not merged. A duplicate checker that raises, returns the wrong type, or runs past `timeout` is logged and treated as "nothing extra found" -- it never fails the dupe-check phase for other trackers.

### Release-name checks

A release-name check enforces a naming rule of your own, such as a group that only releases REPACKs and never PROPERs. It runs in the rename stage. The names are final at that point and nothing on disk has moved yet.

Set `release_name_check` on `PluginDefinition` to a callable that takes a `ReleaseNameCheckRequest` and returns a sequence of `ReleaseNameIssue`:

```python
from nfoforge.plugins.api import (
    PluginDefinition,
    ReleaseNameCheckRequest,
    ReleaseNameIssue,
    ReleaseNameSeverity,
)

def no_proper(request: ReleaseNameCheckRequest) -> list[ReleaseNameIssue]:
    if any("PROPER" in name.upper().split(".") for name in request.names):
        return [ReleaseNameIssue("We release REPACKs, never PROPERs.")]
    return []

plugin = PluginDefinition(
    display_name="My Group",
    version="1.0.0",
    release_name_check=no_proper,
)
```

`request.names` holds every name the release goes out under, without file extensions: a film's single name, or a pack's folder followed by each episode. A name the rename leaves unchanged is listed too. `request.config` and `request.context` are there for rules that depend on settings or metadata.

Each issue has a `severity`:

- `BLOCK` (the default): the name is refused, and the run stops with the message.
- `WARN`: you are asked whether to continue. The command line asks this as the `release_name` question, so an unattended run answers it in advance with `--answer release_name=yes`.

Every enabled plugin's check runs, and messages are prefixed with the plugin's display name. A check that raises, or returns something other than a sequence of `ReleaseNameIssue`, blocks the rename: a rule that could not be applied has not been passed.

### Custom edition/cut contributions

`{edition}` and `{cut}` are backed by a closed, curated table (`EDITION_INFO`/`CUT_EDITION_NAMES` in `nfotokens.utils.rename_normalizations`). A plugin can extend that table rather than fork it: set `custom_editions` on `PluginDefinition` to a sequence of `CustomEditionContribution`, each pairing a `RenameNormalization` (`normalized` display value, `re_gex` case-insensitive detection patterns) with `is_cut`:

```python
from nfoforge.packages.custom_types import RenameNormalization
from nfoforge.plugins.api import CustomEditionContribution, PluginDefinition

plugin = PluginDefinition(
    display_name="My Editions",
    version="1.0.0",
    custom_editions=(
        CustomEditionContribution(
            entry=RenameNormalization("Fan Edit", (r"fan[\s\.\-_]*edit",)),
            is_cut=True,
        ),
    ),
)
```

`is_cut=True` keeps the entry in `{cut}` (so it survives on trackers whose title format switched to `{cut}`, e.g. Aither); `False` makes it Edition-only, appearing in `{edition}` but omitted from `{cut}`, the same way built-in marketing Editions (Criterion, Deluxe, Special, ...) already behave. A contribution's `normalized` name must not collide with another plugin's, or with a built-in `EDITION_INFO` entry -- both are rejected at registration, same as a duplicate Jinja filter or flat filter name.

Jinja filters apply to NFO templates using Jinja syntax. Flat token filters apply to the `{token|filter}` syntax used by filename templates, tracker-title templates, and qBittorrent save-path templates; the same filters are used by their Settings previews.

Loading failures are collected and shown together; one broken plugin does not stop startup. Duplicate IDs and template/filter names are rejected instead of silently overwriting another plugin. A configured but unavailable plugin falls back to built-in behavior without erasing the saved selection.

Use **Settings -> Plugins** to enable or disable external plugin execution, choose the plugin used for each single-select capability, and inspect loaded, failed, or configured-but-unavailable plugins. When plugins are disabled, no local plugin or `nfoforge.plugins` entry point is imported during startup. Saved selections remain intact, and the status table reports that discovery was skipped.

Plugins should raise descriptive exceptions and honor the timeout in their typed request when one is supplied.
