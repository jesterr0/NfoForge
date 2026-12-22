"""The `nfotokens` command."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import difflib
import io
import json
import logging
import os
from pathlib import Path
import sys

from jinja2 import TemplateError, TemplateSyntaxError

from nfotokens import history
from nfotokens.enums import MediaType
from nfotokens.errors import InputError, NfoTokensError
from nfotokens.options import Credits, Overrides
from nfotokens.release import (
    EPISODE_NAME,
    MOVIE_NAME,
    SEASON_NAME,
    Release,
    line_tokens,
    open_release,
    template_engine,
)
from nfotokens.rename_files import RenameExecutor, RenamePlan
from nfotokens.tmdb import fetch, parse_reference
from nfotokens.tokens import FileToken, Tokens
from nfotokens.utils.token_validation import find_unknown_tokens
from nfotokens.version import __version__

EXAMPLES = """\
examples:
  nfotokens tokens Movie.2024.1080p.BluRay.x264-GRP.mkv
  nfotokens rename Show.S01/ --tmdb tv:1396
  nfotokens rename Show.S01/ --tmdb tv:1396 --folder --apply
  nfotokens render movie.mkv --template my.nfo.j2 --out movie.nfo
  nfotokens undo
"""


def main(arguments: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        # a console that cannot show a title's letters still shows the rest
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    args = _parser().parse_args(arguments)
    try:
        return args.run(args)
    except TemplateSyntaxError as error:
        return _fail(f"The template's line {error.lineno}: {error.message}")
    except TemplateError as error:
        return _fail(f"The template: {error}")
    except (NfoTokensError, OSError, UnicodeError) as error:
        return _fail(str(error))
    except KeyboardInterrupt:
        return 130


def _fail(message: str) -> int:
    print(f"nfotokens: {message}", file=sys.stderr)
    return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nfotokens",
        description="Name video releases and fill in NFO templates from their files, "
        "MediaInfo and TMDB.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    about = argparse.ArgumentParser(add_help=False)
    group = about.add_argument_group("about the release")
    group.add_argument("--type", choices=("movie", "series"), help="instead of telling it from the files' names")  # fmt: skip
    group.add_argument("--tmdb", metavar="ID", help="look the title up: 603, movie:603, tv:1396 or its page's address")  # fmt: skip
    group.add_argument("--tmdb-key", metavar="KEY", help="your TMDB API key (or set TMDB_API_KEY)")  # fmt: skip
    group.add_argument("--language", default="en-US", help="TMDB's language (%(default)s)")  # fmt: skip
    group.add_argument("--group", default="", help="your release group, instead of the one in the file's name")  # fmt: skip
    group.add_argument("--releaser", default="", help="your name, for {releasers_name}")
    group.add_argument("--set", action="append", default=[], metavar="TOKEN=VALUE",
                       help="give a token its value; @FILE reads it from a file, usr_... is a token of your own")  # fmt: skip

    tokens = commands.add_parser("tokens", parents=[about], help="list the tokens, or their values for a file")  # fmt: skip
    tokens.add_argument("path", nargs="?", type=Path)
    tokens.add_argument("--all", action="store_true", help="the blank ones too")
    tokens.add_argument("--json", action="store_true")
    tokens.set_defaults(run=_tokens)

    rename = commands.add_parser("rename", parents=[about], help="rename a file, or a folder's files; shows what it would do unless --apply")  # fmt: skip
    rename.add_argument("paths", nargs="+", type=Path, metavar="PATH")
    rename.add_argument("-t", "--template", help="the files' name, in {token}s")
    rename.add_argument("--folder", nargs="?", const="", metavar="TEMPLATE", help="rename the folder too; its own template is optional")  # fmt: skip
    rename.add_argument("--no-sidecars", action="store_true", help="leave subtitles and the like as they are")  # fmt: skip
    rename.add_argument("--apply", action="store_true", help="do it")
    rename.set_defaults(run=_rename)

    render = commands.add_parser("render", parents=[about], help="fill in an NFO template")  # fmt: skip
    render.add_argument("path", type=Path)
    render.add_argument("-t", "--template", required=True, type=Path, metavar="FILE", help="a Jinja template, - for standard input")  # fmt: skip
    render.add_argument("-o", "--out", type=Path, metavar="FILE")
    render.add_argument("--force", action="store_true", help="write over FILE if it exists")  # fmt: skip
    render.set_defaults(run=_render)

    undo = commands.add_parser("undo", help="put the last rename back")
    undo.set_defaults(run=_undo)
    return parser


def _open(path: Path, args: argparse.Namespace) -> Release:
    media_type = MediaType.search_type(args.type) if args.type else None
    tmdb_id = None
    if args.tmdb:
        told, tmdb_id = parse_reference(args.tmdb)
        if told and media_type and told is not media_type:
            raise InputError(f"--tmdb {args.tmdb} is not a {args.type}")
        media_type = told or media_type
    key = args.tmdb_key or os.environ.get("TMDB_API_KEY")
    if tmdb_id and not key:
        raise InputError(
            "--tmdb needs a key: set TMDB_API_KEY, or give --tmdb-key. "
            "One is free at https://www.themoviedb.org/settings/api"
        )
    given = _given(args.set)
    release = open_release(path, media_type=media_type)

    if tmdb_id and key:
        rows = (release.media.series_episode_map or {}).values()
        release.search = fetch(
            tmdb_id,
            release.media.media_type or MediaType.MOVIE,
            key,
            language=args.language,
            seasons={row["season"] for row in rows},
        )
    release.credits = Credits(group=args.group, releaser=args.releaser)
    own = {name: value for name, value in given.items() if _is_own(name)}
    release.overrides = Overrides(
        tokens={name: value for name, value in given.items() if name not in own},
        user_tokens=own,
    )
    return release


def _is_own(name: str) -> bool:
    return name.startswith(("usr_", "prompt_"))


def _given(settings: Sequence[str]) -> dict[str, str]:
    known = Tokens.get_tokens()
    found: dict[str, str] = {}
    for setting in settings:
        name, equals, value = setting.partition("=")
        name = name.strip().strip("{}")
        if not equals:
            raise InputError(f"--set {setting}: write TOKEN=VALUE")
        if name not in known and not _is_own(name):
            near = difflib.get_close_matches(name, known, 1)
            hint = f"; did you mean {near[0]}?" if near else ""
            raise InputError(f"There is no token {name}{hint}")
        if value.startswith("@"):
            value = Path(value[1:]).read_text(encoding="utf-8")
        found[name] = value
    return found


def _tokens(args: argparse.Namespace) -> int:
    if args.path is None:
        about = {
            token.token[1:-1]: token.description
            for token in sorted(
                Tokens.get_token_objects(),
                key=lambda token: isinstance(token, FileToken),
            )
        }
    else:
        about = _open(args.path, args).tokens()
        if not args.all:
            about = {name: value for name, value in about.items() if value}
    if args.json:
        print(json.dumps(about, indent=2, ensure_ascii=False, sort_keys=True))
        return 0
    width = max(map(len, about), default=0)
    for name, value in sorted(about.items()):
        first, *rest = value.splitlines() or [""]
        more = f"  (+{len(rest)} lines)" if rest else ""
        print(f"{name:<{width}}  {first}{more}")
    return 0


def _check_line(template: str, own: Sequence[str]) -> None:
    """A name with a token nobody has would quietly lose that part."""
    known = Tokens.get_tokens(FileToken) | set(own)
    for name in line_tokens(template):
        if name not in known:
            near = difflib.get_close_matches(name, known, 1)
            hint = f"; did you mean {{{near[0]}}}?" if near else ""
            raise InputError(f"{{{name}}} is no token for a name{hint}")


def _rename(args: argparse.Namespace) -> int:
    failed = False
    for path in args.paths:
        release = _open(path, args)
        folder = args.folder
        if folder == "":
            folder = SEASON_NAME if release.is_series else MOVIE_NAME
        template = args.template or (EPISODE_NAME if release.is_series else MOVIE_NAME)
        own = list(release.overrides.user_tokens or {})
        for text in filter(None, (template, folder)):
            _check_line(text, own)
        plan = release.rename_plan(
            template, folder=folder, sidecars=not args.no_sidecars
        )
        failed |= not _carry_out(plan, args.apply)
    if not args.apply:
        print("\nNothing was renamed. Add --apply to do it.")
    return int(failed)


def _show(plan: RenamePlan) -> None:
    for old, new in plan.directory_targets.items():
        print(f"{old}{os.sep}\n  -> {new.name}{os.sep}")
    for old, new in plan.file_targets.items():
        if old.name != new.name:
            print(f"{old.name}\n  -> {new.name}")


def _carry_out(plan: RenamePlan, apply: bool) -> bool:
    if not plan.file_targets and not plan.directory_targets:
        print("Already named so.")
        return True
    _show(plan)
    if not apply:
        if problem := RenameExecutor.problem(plan):
            _fail(f"this would fail: {problem}")
            return False
        return True
    result = RenameExecutor.execute(plan)
    if not result.success:
        _fail(result.message or "the rename failed")
        return False
    history.record(plan)
    print("Renamed. `nfotokens undo` puts it back.")
    return True


def _undo(args: argparse.Namespace) -> int:
    plan = history.last()
    if plan is None:
        return _fail("there is no rename to put back")
    _show(plan)
    result = RenameExecutor.execute(plan)
    if not result.success:
        return _fail(result.message or "it could not be put back")
    history.forget_last()
    print("Put back.")
    return 0


def _render(args: argparse.Namespace) -> int:
    if str(args.template) == "-":
        text = sys.stdin.read()
    else:
        text = args.template.read_text(encoding="utf-8")
    if args.out and args.out.exists() and not args.force:
        raise InputError(f"{args.out} exists; add --force to write over it")
    release = _open(args.path, args)
    engine = template_engine()
    own = release.overrides.user_tokens or {}
    for name in sorted(find_unknown_tokens(text, engine.environment, own)):
        print(f"nfotokens: there is no token {name}; it is blank", file=sys.stderr)
    output = release.render(text, engine=engine)
    if args.out:
        args.out.write_text(output, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
