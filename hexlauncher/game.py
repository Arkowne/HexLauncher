"""Starting Minecraft and reading its output."""
import os
import re
import subprocess
import sys

from minecraft_launcher_lib.command import get_minecraft_command

from . import __version__, packs
from .config import MINECRAFT


def _drop_path(path: str) -> bool:
    path = path.lower()
    return ("gameoverlayrenderer" in path or "/steam/" in path or "/.steam/" in path
            or "steamlinuxruntime" in path or "steam-runtime" in path or "ubuntu12_" in path
            or "/_mei" in path.lower())


def clean_env(env: dict | None = None) -> dict:
    """Drop Steam's runtime libraries and PyInstaller's bundle dir from the game's environment.

    On Steam Deck they make GLFW/GLX fail with "No GLXFBConfigs returned", and the bundled
    libstdc++ hides the system Vulkan/EGL drivers (GLIBCXX version mismatch)."""
    env = dict(os.environ if env is None else env)
    for key in ("LD_PRELOAD", "LD_LIBRARY_PATH"):
        value = env.get(key)
        if not value:
            continue
        kept = [p for p in value.split(":") if p and not _drop_path(p)]
        if kept:
            env[key] = ":".join(kept)
        else:
            env.pop(key, None)
    return env


def start(pack_id: str, account: dict, memory_gb: int) -> subprocess.Popen:
    folder = packs.instance_dir(pack_id)
    command = get_minecraft_command(packs.installed(pack_id)["launch"], MINECRAFT, {
        "username": account["name"],
        "uuid": account["uuid"],
        "token": account["token"],
        "gameDirectory": str(folder),
        "jvmArguments": [f"-Xmx{memory_gb}G"],
        "launcherName": "HexLauncher",
        "launcherVersion": __version__,
        # Mojang's log config also fixes Log4Shell on old versions. It logs XML: see read_output.
        "enableLoggingConfig": True,
    })
    # stdin stays open: Forge may ask a question there on errors, and repeats it forever if it is closed.
    return subprocess.Popen(
        command, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", start_new_session=True,
        env=clean_env() if sys.platform.startswith("linux") else None,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)


def read_output(lines):
    """Turn Minecraft's XML log events into plain lines; other output passes through."""
    prefix = ""
    for line in lines:
        line = line.rstrip("\r\n")
        if "<log4j:Event " in line:
            attrs = dict(re.findall(r'(\w+)="([^"]*)"', line))
            prefix = f"[{attrs.get('thread', '')}/{attrs.get('level', '')}] "
            continue
        if "</log4j:Event>" in line:
            continue
        line = re.sub(r"^\s*<log4j:Message><!\[CDATA\[", lambda _: prefix, line)
        line = re.sub(r"^\s*<log4j:Throwable><!\[CDATA\[", "", line)
        yield re.sub(r"\]\]></log4j:(Message|Throwable)>", "", line)
