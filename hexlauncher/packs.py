"""The catalog, and installing / updating .mrpack files."""
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path, PurePosixPath

from minecraft_launcher_lib import runtime
from minecraft_launcher_lib.install import install_minecraft_version
from minecraft_launcher_lib.mod_loader import get_mod_loader

from .config import CATALOG_URL, INSTANCES, MINECRAFT, TIMEOUT, http, read_json, write_json

MODRINTH = "https://api.modrinth.com/v2"
LOADERS = {"forge": "forge", "neoforge": "neoforge", "fabric-loader": "fabric", "quilt-loader": "quilt"}


class PackError(Exception):
    pass


# --- Catalog -----------------------------------------------------------------

def load_catalog(url: str = CATALOG_URL) -> list[dict]:
    r = http.get(url, timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    for pack in data["packs"]:
        # The id becomes a folder name, so it must be harmless.
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", pack.get("id", "")):
            raise PackError(f"Invalid pack id in the catalog: {pack.get('id')!r}")
        if not pack.get("modrinth") and not pack.get("url"):
            raise PackError(f"Pack {pack['id']} needs a \"modrinth\" or \"url\" field")
    return data["packs"]


def installed_packs() -> list[dict]:
    """Catalog entries of installed packs, so they stay playable without the catalog."""
    states = [installed(p.stem) for p in sorted(INSTANCES.glob("*.json"))]
    return [s["pack"] for s in states if s]


def installed(pack_id: str) -> dict | None:
    """What was installed: {pack, version, label, launch, files}. None if not installed."""
    return read_json(_state_file(pack_id), None) if instance_dir(pack_id).is_dir() else None


def instance_dir(pack_id: str) -> Path:
    return INSTANCES / pack_id


def _state_file(pack_id: str) -> Path:
    return INSTANCES / f"{pack_id}.json"


# --- Finding the latest version ------------------------------------------------

def latest(pack: dict) -> dict:
    """The newest version of a pack: {version, label, url, sha512}.

    `version` is only compared for equality with the installed one."""
    if pack.get("modrinth"):
        return _latest_modrinth(pack)
    # Direct link: the HTTP headers tell when the file changed.
    with http.get(pack["url"], stream=True, timeout=TIMEOUT) as r:
        r.raise_for_status()
        version = (pack.get("version") or r.headers.get("ETag")
                   or r.headers.get("Last-Modified") or r.headers.get("Content-Length") or "unknown")
    return {"version": version, "label": pack.get("version", ""), "url": pack["url"], "sha512": None}


def _latest_modrinth(pack: dict) -> dict:
    r = http.get(f"{MODRINTH}/project/{pack['modrinth']}/version", timeout=TIMEOUT)
    r.raise_for_status()
    versions = r.json()
    if wanted := pack.get("game_version"):
        versions = [v for v in versions if wanted in v["game_versions"]]
    versions = [v for v in versions if v["version_type"] == "release"] or versions
    if not versions:
        raise PackError(f"No version of {pack['name']} found")
    # Newest Minecraft first: a later backport to an old version must not downgrade worlds.
    best = max(versions, key=lambda v: (max(map(_version_key, v["game_versions"])), v["date_published"]))
    files = [f for f in best["files"] if f["filename"].endswith(".mrpack")]
    if not files:
        raise PackError(f"{pack['name']} {best['version_number']} has no .mrpack file")
    file = next((f for f in files if f["primary"]), files[0])
    return {"version": best["id"], "label": best["version_number"], "url": file["url"],
            "sha512": file["hashes"]["sha512"]}


def _version_key(version: str) -> tuple:
    return tuple(map(int, version.split("."))) if re.fullmatch(r"\d+(\.\d+)*", version) else (0,)


# --- Installing ----------------------------------------------------------------

def install(pack: dict, new: dict, report=lambda text, value=0, maximum=0: None) -> None:
    """Install a pack, or update it to `new` (a result of `latest`).

    Everything is downloaded before the instance is touched, so a failed update
    leaves the installed version playable."""
    game = instance_dir(pack["id"])
    staging = INSTANCES / f".{pack['id']}.staging"
    staging.mkdir(parents=True, exist_ok=True)

    report(f"Downloading {pack['name']}")
    mrpack = staging / "pack.mrpack"
    _download([new["url"]], mrpack, new["sha512"])

    with zipfile.ZipFile(mrpack) as zf:
        index = json.loads(zf.read("modrinth.index.json"))

        overrides = {}  # client-overrides win over overrides
        for folder in ("overrides/", "client-overrides/"):
            for name in zf.namelist():
                if name.startswith(folder) and not name.endswith("/"):
                    overrides[_safe(name[len(folder):])] = name

        files = {_safe(f["path"]): f for f in index["files"]
                 if f.get("env", {}).get("client") != "unsupported"}
        files = {path: f for path, f in files.items() if path not in overrides}

        missing = {path: f for path, f in files.items() if _sha512(game / path) != f["hashes"]["sha512"]}
        for i, (path, f) in enumerate(missing.items()):
            report(f"Downloading {PurePosixPath(path).name}", i, len(missing))
            _download(f["downloads"], staging / f["hashes"]["sha512"], f["hashes"]["sha512"])

        launch = _install_game(index["dependencies"], report)

        # Everything is here: apply the changes.
        report(f"Installing {pack['name']}")
        old = (installed(pack["id"]) or {}).get("files", {})
        game.mkdir(parents=True, exist_ok=True)

        # Remove what the pack no longer ships, unless the user changed it.
        for path, digest in old.items():
            if path not in files and path not in overrides and _sha512(game / path) == digest:
                (game / path).unlink()

        shipped = {}
        for path, f in files.items():
            shipped[path] = f["hashes"]["sha512"]
            if path in missing:
                (game / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(staging / shipped[path], game / path)

        # Configs etc.: refresh them, but never overwrite what the user edited.
        for path, name in overrides.items():
            content = zf.read(name)
            shipped[path] = hashlib.sha512(content).hexdigest()
            current = _sha512(game / path)
            if current is None or current == old.get(path):
                (game / path).parent.mkdir(parents=True, exist_ok=True)
                (game / path).write_bytes(content)

    write_json(_state_file(pack["id"]), {
        "pack": pack, "version": new["version"], "label": new["label"] or index.get("versionId", ""),
        "launch": launch, "files": shipped,
    })
    shutil.rmtree(staging)


def _install_game(deps: dict, report) -> str:
    """Install Minecraft, its Java and the mod loader. Returns the version to launch."""
    status = {"text": "", "max": 0}

    def set_status(text):
        status["text"] = text
        report(text, 0, 0)

    callback = {
        "setStatus": set_status,
        "setMax": lambda n: status.update(max=n),
        "setProgress": lambda n: report(status["text"], n, status["max"]),
    }
    minecraft = deps["minecraft"]
    install_minecraft_version(minecraft, MINECRAFT, callback=callback)
    for key, loader in LOADERS.items():
        if key in deps:
            # Forge installers need Java: use the one that was just downloaded with Minecraft.
            info = runtime.get_version_runtime_information(minecraft, MINECRAFT)
            java = runtime.get_executable_path(info["name"], MINECRAFT) if info else None
            return get_mod_loader(loader).install(
                minecraft, MINECRAFT, loader_version=deps[key], callback=callback, java=java)
    return minecraft


def _safe(path: str) -> str:
    """Refuse paths that would escape the instance folder."""
    parts = PurePosixPath(path).parts
    if not parts or path.startswith("/") or ".." in parts or "\\" in path or ":" in path:
        raise PackError(f"Unsafe path in the pack: {path}")
    return "/".join(parts)


def _sha512(path: Path) -> str | None:
    if not path.is_file():
        return None
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha512").hexdigest()


def _download(urls: list[str], target: Path, sha512: str | None) -> None:
    """Download to `target`, trying each mirror. Skipped if already there and valid."""
    if sha512 and _sha512(target) == sha512:
        return
    error = None
    for url in urls:
        try:
            with http.get(url, stream=True, timeout=TIMEOUT) as r:
                r.raise_for_status()
                with open(target, "wb") as f:
                    for chunk in r.iter_content(1 << 16):
                        f.write(chunk)
            if sha512 and _sha512(target) != sha512:
                raise PackError(f"Corrupted download: {url}")
            return
        except (OSError, PackError) as e:  # requests' errors are OSErrors
            error = e
    raise error or PackError("No download link")
