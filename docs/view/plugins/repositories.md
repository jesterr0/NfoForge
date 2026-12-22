# Plugin Repositories

A plugin repository is a web address with a list of plugins. Add one, and NfoForge can install its plugins and tell you when there is a newer version, in the [web UI](../web-ui/web-ui.md) and on the command line.

!!! warning "A plugin can do whatever NfoForge can"
    Plugins run inside NfoForge, with your files and your trackers' logins. NfoForge checks that a file is the one the repository describes, not that it is harmless. Add only a repository whose maker you trust. NfoForge comes with none.

## In the Web UI

**Settings → Plugins** has three tabs:

- **Installed** lists the plugins you have. Each can be turned off, or removed. **Install from a ZIP** takes a file from your own device and shows what is in it first.
- **Available** lists what your repositories have. **Install** and **Update** show what changed before anything is downloaded.
- **Repositories** is where you add and remove them. A private one can have a token.

Nothing is installed or updated by itself. A change happens when NfoForge is started again, because a plugin that is in use cannot be replaced; **Restart now** does that, and **Take back** forgets the change.

The copy that is replaced or removed is kept in `old_plugins`, inside the plugins folder.

From another device, plugins can only be changed once [a login is set](../web-ui/web-ui.md#login). That includes a browser outside the Docker container NfoForge runs in.

## NFO Templates

A repository can hold NFO templates as well. **Settings → Templates → From a repository** lists them. **Look** shows a template's text, and **Add it to my templates** makes a copy that is yours to change. A copy is not updated when the repository's one changes.

## On the Command Line

```
nfoforge plugins repo add https://example.com/plugins.json
nfoforge plugins available
nfoforge plugins install example.my-plugin
nfoforge plugins update
```

| Command | What it does |
| --- | --- |
| `plugins list` | The plugins in the data folder. |
| `plugins available` | What the repositories have. |
| `plugins install ID` | Install from a repository. `--repo URL` picks one when several have it. |
| `plugins install FILE.zip` | Install from a file. |
| `plugins update [ID ...]` | Update all plugins that came from a repository, or the ones named. |
| `plugins remove ID` | Remove a plugin; its copy is kept. |
| `plugins enable ID`, `plugins disable ID` | Load it or not, from the next start. |
| `plugins repo add URL [--token]` | Add a repository, or give one another token. |
| `plugins repo list`, `plugins repo remove URL` | The repositories. |

Installing, updating and removing ask first; `--yes` answers for you. If the web UI is running on the same data folder, the change waits until it is started again.

## What NfoForge Checks

- Addresses must be HTTPS. Plain HTTP only works for this machine and the local network.
- A download must have the size and SHA-256 the repository lists. Otherwise it is not opened.
- A plugin is only updated by the repository it came from. To switch, remove it first.
- A version made for another plugin API, a newer NfoForge, or another system is not offered.
- A token is sent only to the repository's own host, not to a host it redirects to. It is kept in `plugin-repositories.json` in the data folder and never shown again.

## Publishing Your Own

A repository is one JSON file and the plugins' ZIPs, on any web server.

1. Say what your plugin is in its `nfoforge-plugin.toml`. `version` and `api_version` are needed here; the rest is optional:

    ```toml
    schema_version = 1
    id = "example.my-plugin"
    module = "plugin_my_plugin"
    name = "My Plugin"
    version = "1.2.0"
    api_version = 3
    summary = "What it does, in a line"
    author = "You"
    homepage = "https://example.com/my-plugin"
    min_app = "2.1.0"
    ```

2. Zip its folder, one ZIP per version, all in one folder. To say what changed, put a text with the same name beside it: `my-plugin-1.2.0.md`.
3. Write the JSON file, then upload the folder:

    ```
    nfoforge plugins index FOLDER --name "My plugins"
    ```

    If the ZIPs are kept elsewhere, such as in a release, add `--base-url https://example.com/files`.

For a compiled plugin, make one ZIP per system. The Python version and system are read from names like `module.cp313-win_amd64.pyd`; if yours do not have them, put them at the end of the ZIP's name: `my-plugin-1.2.0-cp313-win_amd64.zip`.

NFO templates go into a folder named `templates` beside the ZIPs, one `.txt` file each. The file's name is the template's name. To say what a template is, put a text with the same name beside it: `My NFO.md`. A folder with templates and no ZIPs works too.

### With GitHub Pages

This workflow publishes the ZIPs in a repository's `plugins` folder whenever they change:

```yaml
name: Plugin repository
on:
  push:
    branches: [main]
    paths: ["plugins/**"]
permissions:
  contents: read
  pages: write
  id-token: write
jobs:
  publish:
    runs-on: ubuntu-latest
    environment: github-pages
    steps:
      - uses: actions/checkout@v4
      - run: docker run --rm -e PUID="$(id -u)" -e PGID="$(id -g)" -v "$PWD/plugins:/plugins" ghcr.io/jesterr0/nfoforge plugins index /plugins --name "My plugins"
      - uses: actions/upload-pages-artifact@v3
        with:
          path: plugins
      - uses: actions/deploy-pages@v4
```

Its address is then `https://USER.github.io/REPOSITORY/plugins.json`. On Gitea, run the same command and commit the folder: the file's raw address works as the repository's, with a token if it is private.

### The File

```json
{
  "schema": 1,
  "name": "My plugins",
  "plugins": [
    {
      "app": "nfoforge",
      "id": "example.my-plugin",
      "name": "My Plugin",
      "summary": "What it does, in a line",
      "versions": [
        {
          "version": "1.2.0",
          "api": 3,
          "min_app": "2.1.0",
          "date": "2026-12-22",
          "changes": "What changed",
          "files": [
            {
              "url": "my-plugin-1.2.0.zip",
              "sha256": "…",
              "size": 20480,
              "python": "3.13",
              "platform": "win_amd64"
            }
          ]
        }
      ]
    }
  ]
}
```

Templates are listed beside the plugins:

```json
"templates": [
  {
    "app": "nfoforge",
    "name": "My NFO",
    "summary": "What it looks like, in a line",
    "url": "templates/My%20NFO.txt",
    "sha256": "…",
    "size": 1830
  }
]
```

`url` may be relative to the file itself. `python` and `platform` are left out for a plugin that runs anywhere. Entries with another `app` are passed over, so one file can serve several programs.
