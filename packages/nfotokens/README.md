# nfotokens

Name video releases and fill in NFO templates from their files, MediaInfo and TMDB.

It is the token engine of [NfoForge](https://github.com/jesterr0/NfoForge), usable without it: as a command, or from Python.

```sh
pip install nfotokens
```

Python 3.13 or newer. On Linux, MediaInfo's library may have to be installed (`libmediainfo0v5` on Debian and Ubuntu); on Windows and macOS it comes along.

## The command

**See what is known about a file:**

```console
$ nfotokens tokens Some.Movie.2024.1080p.BluRay.x264-GRP.mkv
audio_channel_s   5.1
audio_codec       DD
release_year      2024
title             Some Movie
...
```

Without a file it lists every token and what it stands for.

**Rename.** It only shows the new names until you add `--apply`. Subtitles and other files named after a video follow it, a name that is taken stops everything before anything changes, and `nfotokens undo` puts the last rename back.

```sh
nfotokens rename Some.Show.S01/
nfotokens rename Some.Show.S01/ --folder --apply
nfotokens rename movie.mkv -t "{title_clean} {release_year} {resolution} {video_codec}{:opt=-:release_group}"
```

**Fill in an NFO,** written as a [Jinja](https://jinja.palletsprojects.com/) template:

```sh
nfotokens render movie.mkv --template my.nfo.j2 --out movie.nfo --set release_notes=@notes.txt
```

**Look the title up.** Without this, the title, year and episode names are read from the file's name. With `--tmdb` they come from TMDB, along with its ids, plot and more. The key is your own ([free](https://www.themoviedb.org/settings/api)), from `TMDB_API_KEY` or `--tmdb-key`:

```sh
nfotokens rename Some.Show.S01/ --tmdb tv:1396
```

These work with `tokens`, `rename` and `render`:

| Option | |
| --- | --- |
| `--set TOKEN=VALUE` | Give a token its value. `@FILE` reads it from a file. A name starting with `usr_` is a token of your own. |
| `--group NAME` | Your release group, instead of the one in the file's name |
| `--type movie\|series` | Instead of telling it from the files' names |

## Templates

A file's name is one line of `{tokens}`:

| | |
| --- | --- |
| `{title}` | The token's value |
| `{season_number\|zfill(2)}` | With a filter |
| `{:opt=-:release_group}` | With a `-` in front, unless it is blank |

An NFO is a Jinja template, where tokens are plain variables: `{{ title }}`, `{% if hybrid %}...{% endif %}`.

NfoForge's documentation has [every token](https://jesterr0.github.io/NfoForge/view/token-replacer/tokens.html) and [all of the filters](https://jesterr0.github.io/NfoForge/view/token-replacer/flat.html).

## From Python

```python
from nfotokens import Overrides, open_release

release = open_release("Some.Show.S01/")
release.overrides = Overrides(tokens={"edition": "Uncut"})

release.tokens()  # {"title": "Some Show", ...}
release.title("{title} S{season_number|zfill(2)}")
release.render("{{ title }}\n{{ media_info_short }}")

plan = release.rename_plan("{title_clean} S{season_number}E{episode_number}")
plan.file_targets  # {old path: new path}; nothing is renamed yet
```

A program that has its own idea of what a release is gives it to `TokenReplacer` directly, which is what NfoForge does.

It logs to the standard `nfotokens` logger. Everything it raises on purpose is an `NfoTokensError`.

Until 1.0, a minor version may change the Python interface.

## Licence

GPL-3.0-or-later, like NfoForge.
