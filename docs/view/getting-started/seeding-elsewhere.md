# Seeding From Another Machine

You encode or remux on one machine, and your torrent client runs on another: a NAS, an Unraid server or a seedbox. NfoForge renames the release, and then has to get it there under its new name before the torrent can seed.

**Send releases to**, under **Settings > General**, does that. This page has a walkthrough for [a machine in your network](#a-nas-or-server-in-your-network) and for [a seedbox](#a-seedbox), and what to do when [it does not work](#when-it-does-not-work).

## Which One Do I Need?

| Where the torrent client runs | Set **Send releases to** to | qBittorrent's **Save path** |
| --- | --- | --- |
| On the same machine | Nothing | Source location |
| On the same machine, and your files should keep their names | Nothing. Use [Seed hard links from](../web-ui/web-ui.md#keeping-your-files-as-they-are) | Source location |
| On a NAS, server or PC in your network | [A share](#a-nas-or-server-in-your-network): `\\tower\media\movies` | Template |
| On a seedbox, or anywhere outside your network | [An rclone remote](#a-seedbox): `seedbox:movies` | Template |

## What Happens on Upload

1. The files get their new names on your machine.
2. NfoForge looks at the folder on the other machine, and does what is needed for each file:

    | What is there | What NfoForge does |
    | --- | --- |
    | Nothing | Sends it |
    | The file with its **new** name: you sent it already | Uses it |
    | The file with its **old** name: you sent it before the rename | Renames it there |
    | Another file with the new name, or half of this one | Stops, and says which |

3. Only then does the release go to the trackers. **If it cannot be sent, it is not uploaded.**
4. The torrent is added to your client. qBittorrent reads the files and compares them with the torrent before it seeds, and NfoForge [says whether it does](../web-ui/web-ui.md#is-it-seeding).

Your own files stay where they are. On the other machine nothing is written over, and nothing is deleted but what NfoForge itself did not finish sending. A file has its final name only once it is whole.

## Two Paths for One Folder

The machines see the same folder under different paths, so there are two settings, and they have to mean the same place:

- **Send releases to** is the folder **as NfoForge reaches it**.
- qBittorrent's **Template** save path is the folder **as qBittorrent sees it**. When qBittorrent runs in Docker, that is the path inside its container.

Both take [file name tokens and filters](../token-replacer/flat.md#filters). Write the tokens the same way in both:

| | Send releases to | qBittorrent's template |
| --- | --- | --- |
| One folder for everything | `\\tower\media\movies` | `/media/movies` |
| A folder per letter | `\\tower\media\movies\{title\|initial}` | `/media/movies/{title\|initial}` |
| The same, with _The Matrix_ under M | `\\tower\media\movies\{title\|no_article\|initial}` | `/media/movies/{title\|no_article\|initial}` |
| A folder per year | `\\tower\media\movies\{release_year}` | `/media/movies/{release_year}` |

The folder before the first token has to exist: if a share is not connected, NfoForge must not fill in a folder on your own disk instead. The folders after it are made when they are needed.

## A NAS or Server in Your Network

For example, Unraid with qBittorrent in Docker. The server is called `tower`, shares `media`, and qBittorrent's container has that share mounted as `/media`.

1. Open `\\tower\media\movies` in Explorer, and make sure you can create a file there. On Linux or macOS, mount the share first.
2. In NfoForge, open **Settings > General** and set **Send releases to** to `\\tower\media\movies\{title|initial}`. On Linux it is the mounted path, such as `/mnt/tower/movies/{title|initial}`.
3. Press **Test the folder releases are sent to**. It says whether the folder is there and how much room it has.
4. Open **Settings > Torrent clients > qBittorrent**. Set **Save path** to **Template**, and the template to `/media/movies/{title|initial}`.
5. Save.

To find the path qBittorrent sees, look at a torrent that seeds from that folder: its save path in qBittorrent is the one to write.

NfoForge in Docker on the same server does not need a share. Mount the media at the same path in both containers.

## A Seedbox

A machine outside your network has no share. NfoForge sends to it with [rclone](https://rclone.org/), a free program that speaks SFTP, FTP, WebDAV and more. You add your seedbox to rclone once. Its address and login stay in rclone's configuration; NfoForge never has them.

### 1. Get rclone

| How you run NfoForge | rclone |
| --- | --- |
| The Windows, Linux or macOS release | It is there: `tools/rclone` in NfoForge's folder |
| Docker | It is there. The commands below run [in the container](../cli/docker.md#sending-to-a-seedbox) |
| From source | [Install it](https://rclone.org/install/), 1.65 or newer. A Linux distribution's own package is often older |

An rclone of your own works too: give its path under **Settings > Tools**. All of them share your user's configuration, so a remote you have already is found.

### 2. Add Your Seedbox to rclone

Have your seedbox's SFTP address, port, user name and password at hand: your provider's page lists them, often under SFTP or SSH. Open a terminal as the user that NfoForge runs as, and run `rclone config`. With the rclone of a release, open the terminal in NfoForge's folder and give its path:

```powershell
.\tools\rclone\rclone.exe config
```

On Linux and macOS that is `./tools/rclone/rclone config`. Write the other commands on this page the same way.

| It asks | Answer |
| --- | --- |
| New remote | `n` |
| name | `seedbox`, or any other name of two characters or more |
| Storage | `sftp` |
| host | The address, without `sftp://` |
| user | Your user name |
| port | Yours; many seedboxes do not use 22 |
| password | `y`, and type it twice. With an SSH key, `n`, and give the key's path at `key_file` |
| Everything else | Enter, for the default |
| Keep this remote | `y`, then `q` |

Then see that it works, and find the folder your torrents are in:

```bash
rclone lsd seedbox:
rclone lsd seedbox:downloads
```

<!-- prettier-ignore -->
!!! tip
    rclone does not check that the server is the one you connected to last time, unless you give it a list of known servers. If you have connected with `ssh` before: `rclone config update seedbox known_hosts_file ~/.ssh/known_hosts`.

### 3. Set Up NfoForge

1. Open **Settings > General** and set **Send releases to** to `seedbox:downloads/movies/{title|initial}`: the remote's name, a colon, and the folder as `rclone lsd` showed it. A path without a `/` after the colon starts in your home folder there.
2. Press **Test the folder releases are sent to**.
3. Open **Settings > Torrent clients > qBittorrent**. Set **Save path** to **Template**, and write the folder's full path on the seedbox, such as `/home/you/downloads/movies/{title|initial}`. **Source location** does not work here, since qBittorrent does not know rclone's remotes.
4. Save.

The release's page shows where the release is sent. It only checks that rclone knows the remote; the connection is made on upload.

## Sending It Yourself

You do not have to wait for NfoForge to send the release. Send it with any program you like, before or while you prepare the upload, **under the name it has on your machine**. On upload, NfoForge finds it and gives it its new names there.

- Put it in the folder before the first token (`movies`) or in the one it belongs in (`movies/M`).
- Send a season as its folder, not as loose files.
- Let it finish before you press **Upload**. A file that is not whole yet has another size, so NfoForge does not take it for the release and sends its own.
- A file counts as the same when its old name and its size match. qBittorrent checks the content.

<!-- prettier-ignore -->
!!! warning
    Renaming a file that another torrent already seeds stops that torrent from seeding. Send a copy under another name if you need both.

## Slow Connections

| Upload speed | 10 GB | 50 GB |
| --- | --- | --- |
| 20 Mbps | 1 h 10 min | 5 h 30 min |
| 100 Mbps | 15 min | 1 h 10 min |
| 1 Gbps | 1 min 20 s | 7 min |

- **The upload waits for it.** Other releases in the queue wait as well. Sending the release yourself while you work on its screenshots saves that time.
- **A file cannot be resumed.** rclone tries again by itself when the connection fails, but starts that file over. Of a season, the files that arrived are kept, and the next try sends only the rest. If your connection is often interrupted, [send the release yourself](#sending-it-yourself) with a program that resumes, such as WinSCP or FileZilla.
- **To leave room for other traffic**, set the environment variable `RCLONE_BWLIMIT` for NfoForge, for example to `5M` for 5 MiB per second. Every option of rclone has such a variable.

## Stopping and Trying Again

**Stop the upload** stops the sending too, and NfoForge removes what is not finished. If it cannot, because the connection is what failed, a file that ends in `.nfoforge` stays behind. The next try of the same release removes it, or you can delete it. In a folder or share, such a file is called `.nfoforge-….part`, and is only left when NfoForge itself was closed; delete it.

A release that was sent, but then failed to upload, is still there. The next try finds it.

## Other Torrent Clients

The sending works with every client, but only qBittorrent can be told another folder for each release. For the others:

- **Deluge, Transmission, rTorrent**: use no tokens in **Send releases to**, and set the client's **Folder** in NfoForge to the same place as the client sees it.
- **Watch folder**: use no tokens, and have the client that watches it save there.

To leave a release out, untick adding it to your torrent client under **Upload options**. It is then not sent either.

## When It Does Not Work

`nfoforge config check`, or **Settings > Check**, reports a folder that cannot be reached and an rclone that is missing, too old or without your remote.

| What it says | What to do |
| --- | --- |
| The folder to send releases to cannot be reached | The share is not connected, or the folder before the first token does not exist. Open it in your file manager as the user NfoForge runs as. A drive letter such as `Z:` is often missing for programs started another way; use `\\server\share` instead |
| The folder to send releases to is not a full path | Start with a drive, `\\server\share` or `/`. An rclone remote needs its colon: `seedbox:movies` |
| …with rclone, which was not found | [Get rclone](#1-get-rclone), or give its path under **Settings > Tools** |
| rclone … is too old | Install it from [rclone.org](https://rclone.org/downloads/) instead of from your system's packages |
| rclone has no remote with the name … | The name has to match `rclone listremotes`. rclone keeps a configuration per user: run `rclone config` as the user NfoForge runs as, or point `RCLONE_CONFIG` at the file |
| The folder to send releases to does not exist | See what `rclone lsd seedbox:` lists. The folder before the first token is not made for you |
| rclone: … couldn't connect, … unable to authenticate | Try `rclone lsd seedbox:` in a terminal. If that fails as well, correct the remote with `rclone config` |
| An rclone configuration with a password | NfoForge cannot type it. Set `RCLONE_CONFIG_PASS` for NfoForge |
| Another file has this name already, or it was not sent whole | Look at the file it names. Delete it if it is half of this release; NfoForge does not delete it for you |
| There is not enough room | Free some space, or send to another folder |
| Uploaded, not seeding | The two settings [do not mean the same folder](#two-paths-for-one-folder). In qBittorrent, compare the torrent's save path with where the files are, correct it there and recheck. Then correct the template |
