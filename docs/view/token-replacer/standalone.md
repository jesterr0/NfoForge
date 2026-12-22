# Without NfoForge

The TokenReplacer is a package of its own, **nfotokens**, for naming files and filling in NFO templates with no profile, tracker or upload involved. It has the same [tokens](tokens.md), [flat strings](flat.md) and [multi-line templates](multi-line.md).

!!! note

    nfotokens is not on PyPI yet. Until it is, install it from the repository:

    ```sh
    pip install "nfotokens @ git+https://github.com/jesterr0/NfoForge.git@dev#subdirectory=packages/nfotokens"
    ```

    In a source checkout of NfoForge it is already installed.

| Command | |
| --- | --- |
| `nfotokens tokens FILE` | Every token's value for a file |
| `nfotokens rename PATH` | The new names of a file, or of a folder's files. `--apply` renames them |
| `nfotokens undo` | Puts the last rename back |
| `nfotokens render FILE -t TEMPLATE -o OUT` | Fills in an NFO template |

`nfotokens rename --help` lists the options: your own template, TMDB, your group, and values set by hand. The [package's README](https://github.com/jesterr0/NfoForge/tree/main/packages/nfotokens) has examples, and how to use it from Python.

A template can use what NfoForge gives it and nfotokens does not have, such as screenshots and release notes. Those tokens are blank unless `--set` gives them a value.
