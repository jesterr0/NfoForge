# Plugin Repositories

A plugin repository is a web address with a list of plugins. Add one, and NfoForge can install its plugins and tell you when there is a newer version, in the [web UI](../web-ui/web-ui.md) and on the command line.

!!! warning "A plugin can do whatever NfoForge can"
    Plugins run inside NfoForge, with your files and your trackers' logins. NfoForge checks that a file is the one the repository describes, not that it is harmless. Add only a repository whose maker you trust. NfoForge comes with none.

## Adding One

1. Open **Settings → Plugins → Repositories**, paste the address of its JSON file, and a token if it is private.
2. Under **Available**, press **Install** beside a plugin.
3. Turn on **Enable plugins** under **Settings → General**, if it is off.
4. Press **Restart now**.

The address depends on where the repository is kept:

| Where | Address | Token, if it is private |
| --- | --- | --- |
| [Enc0re](#on-an-enc0re-site) | `https://SITE/api/v1/plugins.json` | A read-only one, from **Account → API tokens** on the site. It always takes one |
| GitHub | `https://raw.githubusercontent.com/OWNER/REPOSITORY/main/plugins/plugins.json` | A fine-grained one for that repository, with **Contents: Read-only** |
| Gitea | `https://HOST/OWNER/REPOSITORY/raw/branch/main/plugins/plugins.json` | One with **repository: Read**. It reads every repository you can |
| GitHub Pages or a web server | Where `plugins.json` is | None |

The repository's maker may use another branch or folder; go by the address they give you.

To make a repository of your own, see [Publishing Your Own](#publishing-your-own).

## In the Web UI

**Settings → Plugins** has three tabs:

- **Installed** lists the plugins you have. Each can be turned off, or removed. **Install from a ZIP** takes a file from your own device and shows what is in it first.
- **Available** lists what your repositories have. **Install** and **Update** show what changed before anything is downloaded.
- **Repositories** is where you add and remove them. A private one can have a token.

When a plugin you have gets a newer version, the side menu says so. NfoForge reads your repositories for that once a day while its page is open; **Refresh** under **Available** reads them right away. **Look for new versions** in Settings turns the daily look off.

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

Installing, updating and removing ask first; `--yes` answers for you. If the web UI is running on the same data folder, the change waits until it is started again. `plugins update` fails when a repository it needs cannot be read, so a script notices.

## What NfoForge Checks

- Addresses must be HTTPS. Plain HTTP only works for this machine and the local network.
- A download must have the size and SHA-256 the repository lists. Otherwise it is not opened.
- A plugin is only updated by the repository it came from. To switch, remove it first.
- A version made for another plugin API, a newer NfoForge, or another system is not offered.
- A token is sent only to the repository's own host, not to a host it redirects to. It is kept in `plugin-repositories.json` in the data folder, as plain text, and never shown again. Do not share that file.

## Publishing Your Own

A repository is one JSON file and the plugins' ZIPs. Pick where to keep them:

| Where | Good for | Who can read it |
| --- | --- | --- |
| [Enc0re](#on-an-enc0re-site) | A group that has a site | Its members. Access is taken away for one member at a time |
| [A git repository](#in-a-git-repository) on GitHub or Gitea | Plugins you keep in git anyway | Anyone, or with a private one whoever has an account there and may read it |
| [GitHub Pages](#with-github-pages) | Plugins for everyone, with the JSON file written for you | Anyone |

On an Enc0re site only steps 1 and 2 are needed, and the text beside the ZIP is not: the site writes the JSON file. Anywhere else, do all three.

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

### On an Enc0re Site

[Enc0re](https://github.com/jesterr0/enc0re) is a site for a group's claims. From version 0.5.0 it is also a plugin repository for the group's members, who need no account anywhere else.

To publish, as a manager of the site:

1. On its **Tools** page, add a tool for the plugin, once. If there is no Tools page, an admin turns the module on under **Settings → Modules**.
2. Choose **New release** and pick the plugin's ZIP. The version is filled in from it. For a compiled plugin, pick the ZIP of every system.
3. Write what changed, and publish. NfoForge shows that text with the update.

To install, as a member:

1. On the site, make a **read-only** token under **Account → API tokens**.
2. In NfoForge, add the address the **Tools** page shows, `https://SITE/api/v1/plugins.json`, with that token.

To take a member's access away, revoke their token on the site under **Members**, or deactivate them. NfoForge then says that the repository refuses the token. What they already installed stays with them and keeps working.

A member who resets their password or changes their two-factor login there needs a new token. The site does not keep NFO templates; put those in a git repository.

NfoForge can also [ask the site who has claimed a release](../web-ui/web-ui.md#your-groups-claims) before you upload it.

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

Its address is then `https://USER.github.io/REPOSITORY/plugins.json`. GitHub Pages can be read by anyone, so use [a git repository](#in-a-git-repository) for plugins that are private.

### In a Git Repository

This works on any git host that serves raw files over HTTPS, for a public or a private repository. Commit the ZIPs as they are: NfoForge does not install from a folder of unpacked files.

1. Make a repository with this in it:

    ```text
    .gitattributes
    plugins/
      my-plugin-1.2.0.zip
      my-plugin-1.2.0.md        what changed, optional
      templates/                optional
        My NFO.txt
    ```

2. Put the line `* -text` in `.gitattributes` before you commit anything else. Without it git may change the line ends of a template, which then no longer has the SHA-256 the JSON file lists.
3. Run `nfoforge plugins index plugins --name "My plugins"`, which writes `plugins/plugins.json`.
4. Commit and push it all together.
5. Give out the **raw** address of `plugins.json`, not that of the page that shows it:

    | Host | Address |
    | --- | --- |
    | GitHub | `https://raw.githubusercontent.com/OWNER/REPOSITORY/main/plugins/plugins.json` |
    | Gitea | `https://HOST/OWNER/REPOSITORY/raw/branch/main/plugins/plugins.json` |

For a **private** repository, each user needs an account on the host that may read it, and an access token of their own, which they enter with the address:

- **GitHub:** **Settings → Developer settings → Personal access tokens → Fine-grained tokens**. Pick the repository's owner as the resource owner, only that repository, and the permission **Contents: Read-only**. An organization may have to approve it first. For a repository of another person's own account, a fine-grained token cannot be made; it takes a classic one with the `repo` scope, which can do much more, so an organization or another host is the better place.
- **Gitea:** **Settings → Applications → Manage Access Tokens**, with **repository: Read** and nothing else. It cannot be limited to one repository: it reads every one its user can.

To take somebody's access away, remove them from the repository.

On the command line, `nfoforge plugins repo add URL --token` asks for it. Adding the same address again replaces the token.

### Publishing an Update

1. Raise `version` in `nfoforge-plugin.toml`, and in the plugin's `PluginDefinition`.
2. Add the new ZIP beside the old ones. Do not replace a ZIP: a new version is only seen by its number.
3. Run `nfoforge plugins index` again and publish the ZIP and the JSON file together.

Keep a few older versions, for those whose NfoForge is too old for the newest. An `api_version` other than the one NfoForge has is not offered to it.

### Large Plugins

Git keeps every ZIP for good. For large ones in a public repository, put the ZIPs in one release and the JSON file in git:

```
nfoforge plugins index FOLDER --name "My plugins" --base-url https://github.com/OWNER/REPOSITORY/releases/download/plugins
```

All the ZIPs in the folder have to be in that one release. `--base-url` is put before the templates too, and a release has no folders, so give templates a repository of their own. ZIPs in a release of a private GitHub repository cannot be read this way; commit those instead.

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

## When Something Does Not Work

| What it says | What to do |
| --- | --- |
| It asks for a token, or refuses the one given | The repository is private, or the token has run out, was revoked, or may not read it. Add the address again with a new token |
| There is nothing at its address (HTTP 404) | Check the address. Many hosts also say this of a private repository when there is no token, and Gitea when the address is that of the page that shows the file instead of the raw one. An Enc0re site says it while its Tools module is off, or before version 0.5.0 |
| This is not a plugin repository (no JSON) | The address is that of a web page. Use the raw file's |
| What was downloaded is not the file the repository describes | The ZIP or template was changed after the JSON file was written: run `plugins index` again. For a template, see `.gitattributes` [above](#in-a-git-repository) |
| Does not fit | It is made for another plugin API, NfoForge version, Python or system. The line below the plugin says which |
| Installed from elsewhere | Another repository installed it. Remove it first to switch |
| A new version does not show | Press **Refresh**. Some hosts keep a raw file for a few minutes. Then check that its version number is higher, and that the JSON file was written again |
| It was installed but does nothing | Restart NfoForge, see that **Enable plugins** is on under **Settings → General**, and pick the plugin at the top of **Settings → Plugins** if it does one of the jobs listed there |

To go back to the version before, take its copy from `old_plugins`, inside the plugins folder, and put it in place of the newer one while NfoForge is closed.
