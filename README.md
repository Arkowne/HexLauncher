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
| `logs.py` | Finding logs and sharing them on mclo.gs |
| `ui.py` | Window |

On Windows, `patch.py` (at the repo root, or next to `HexLauncher.exe` in a build) is run in a
background thread at startup. It is bundled in the Windows build; editing the copy next to the exe
overrides the bundled one.

Tests: `uv run pytest`

## Build

Les icones sont a la racine : `icon.png`, `HexLauncher.ico` (Windows), `HexLauncher.icns` et
`HexLauncher.iconset/` (macOS).

| Cible | Commande | Resultat |
| --- | --- | --- |
| Windows | `packaging\build_windows.ps1` | `release/HexLauncher-<version>-windows-x86_64.zip` et `HexLauncher-Setup-<version>.exe` (Inno Setup) |
| macOS | `./packaging/build_macos.sh` | `release/HexLauncher-<version>-macos-<arch>.dmg` |
| Steam Deck / Linux | `./packaging/build_steamdeck.sh` | `release/HexLauncher-<version>-steamdeck-<arch>.tar.gz` |

Chaque script cree son propre environnement `.venv-build` et installe PyInstaller. La version
vient de la variable `VERSION` (defaut `0.1.0`).

Sur Steam Deck, extraire l'archive puis lancer `steamdeck/install.sh` (sans root) : il installe
le binaire dans `~/.local/share/HexLauncher`, cree le raccourci de bureau et explique comment
l'ajouter a Steam.

Le workflow `.github/workflows/build.yml` construit les trois cibles sur chaque push et publie
les fichiers dans la release GitHub pour les tags `v*`.
