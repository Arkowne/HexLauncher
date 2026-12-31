"""Finding game logs and sharing them on mclo.gs."""
from pathlib import Path

from .config import TIMEOUT, http

MCLOGS_API = "https://api.mclo.gs/1/log"


def latest_log(game_dir: Path) -> Path:
    return game_dir / "logs" / "latest.log"


def latest_crash_report(game_dir: Path) -> Path | None:
    reports = (game_dir / "crash-reports").glob("crash-*.txt")
    return max(reports, key=lambda p: p.stat().st_mtime, default=None)


def upload(content: str) -> str:
    """Upload a log to mclo.gs and return its share URL."""
    response = http.post(MCLOGS_API, data={"content": content}, timeout=TIMEOUT)
    response.raise_for_status()
    data = response.json()
    if not data.get("success"):
        raise RuntimeError(data.get("error") or "mclo.gs refused the log")
    return data["url"]
