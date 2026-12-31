"""Where things live on disk, and the settings file."""
import json
import os
import sys
from pathlib import Path

import requests

from . import __version__


def _data_dir() -> Path:
    if custom := os.environ.get("HEXLAUNCHER_HOME"):
        return Path(custom).expanduser().absolute()
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"]) / "HexLauncher-data"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/HexLauncher-data"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "HexLauncher-data"


DATA = _data_dir()
MINECRAFT = DATA / "minecraft"  # game versions, libraries, assets, java: shared by all packs
INSTANCES = DATA / "instances"  # one folder per pack: mods, configs, worlds
SETTINGS = DATA / "settings.json"
CATALOG_URL = "https://hexhal.com/hexlauncher/catalog.json"

DEFAULT_SETTINGS = {
    "client_id": "",  # Azure app id, only needed for Microsoft accounts
    "memory_gb": 4,
    "auto_update": True,
    "show_console": False,
    "account": "",
}

http = requests.Session()
http.headers["User-Agent"] = f"HexLauncher/{__version__}"
TIMEOUT = 30


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except FileNotFoundError:
        return default


def write_json(path: Path, data) -> None:
    """Write atomically, readable by the current user only (accounts hold tokens)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with open(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    tmp.replace(path)


def load_settings() -> dict:
    return DEFAULT_SETTINGS | read_json(SETTINGS, {})
