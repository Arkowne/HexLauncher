# HexLauncher

A small Minecraft launcher for `.mrpack` modpacks.

- Offline and Microsoft accounts, each usable without the other
- A catalog of modpacks, hosted on Modrinth or anywhere else
- Installs one or several packs and keeps them up to date
- Game console you can show or hide at any time
- Downloads Minecraft, Java and the mod loader (Fabric, Quilt, Forge, NeoForge) by itself

## Run

```sh
uv run hexlauncher
```

Or without uv: `pip install .` then `hexlauncher`. Needs Python 3.11+.

Select several packs with Ctrl or Shift to install or update them together.

## Catalog

The catalog is a JSON file read from <https://hexhal.com/hexlauncher/catalog.json>
(`CATALOG_URL` in `config.py`). `catalog.example.json` is a starting point:

```json
{
  "packs": [
    {
      "id": "fabulously-optimized",
      "name": "Fabulously Optimized",
      "description": "Better performance and graphics.",
      "modrinth": "fabulously-optimized"
    },
    {
      "id": "my-pack",
      "name": "My Pack",
      "description": "Hosted on my own server.",
      "url": "https://example.com/my-pack.mrpack"
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `id` | Unique, used as the folder name: letters, digits, `-` and `_` |
| `modrinth` | Modrinth project slug. The newest release for the newest Minecraft version is used |
| `game_version` | Optional, with `modrinth`: stay on this Minecraft version |
| `url` | Direct link to a `.mrpack`, instead of `modrinth` |
| `version` | Optional, with `url`: change it to trigger an update. Without it, the server's `ETag` / `Last-Modified` header is used |

## Updates

Updates are looked for at startup, and installed when you press **Install / Update** or **Play**
(the latter can be turned off in Settings). An update:

- removes the mods the pack no longer contains
- keeps your worlds, the mods you added and the config files you edited
- is fully downloaded first, so a failed download leaves the old version playable

An update can move a pack to a newer Minecraft version. Use `game_version` to prevent that.

## Microsoft accounts

Microsoft requires every launcher to have its own client ID. Offline accounts do not need this.

1. Register an app on <https://portal.azure.com> (App registrations), for **personal Microsoft accounts**.
2. In Authentication, enable **Allow public client flows**.
3. Request access to the Minecraft API for this app: <https://aka.ms/mce-reviewappid>.
4. Paste the Application (client) ID in HexLauncher's Settings.

Offline accounts only work in singleplayer and on servers with `online-mode=false`.

## Files

Everything is in `~/.local/share/HexLauncher-data` (Linux), `%APPDATA%\HexLauncher-data` (Windows) or
`~/Library/Application Support/HexLauncher-data` (macOS). Set `HEXLAUNCHER_HOME` to use another folder.

- `instances/<id>/`: one pack, with its worlds. Delete the folder to uninstall it.
- `accounts.json`: contains login tokens, do not share it.

## Code

| File | Role |
| --- | --- |
| `config.py` | Folders and settings |
| `accounts.py` | Offline and Microsoft login |
| `packs.py` | Catalog, install and update |
| `game.py` | Launching and reading the output |
| `ui.py` | Window |

Tests: `uv run pytest`
