import hashlib
import io
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from hexlauncher import accounts, game, logs, packs


@pytest.fixture
def web():
    """A tiny web server: web.files maps paths to contents."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = server.files.get(self.path)
            self.send_response(200 if body is not None else 404)
            if body is not None:
                self.send_header("ETag", hashlib.md5(body).hexdigest())
            self.end_headers()
            try:
                self.wfile.write(body or b"")
            except OSError:
                pass

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.files = {}
    server.url = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


@pytest.fixture
def pack(web, tmp_path, monkeypatch):
    monkeypatch.setattr(packs, "INSTANCES", tmp_path)
    monkeypatch.setattr(packs, "_install_game", lambda deps, report: deps["minecraft"])
    return {"id": "test", "name": "Test", "url": f"{web.url}/test.mrpack"}


def publish(web, mods, overrides, **extra):
    files = []
    for path, body in mods.items():
        web.files["/" + path] = body
        files.append({"path": path, "downloads": [f"{web.url}/{path}"],
                      "hashes": {"sha512": hashlib.sha512(body).hexdigest()}, **extra})
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr("modrinth.index.json", json.dumps(
            {"versionId": "1", "files": files, "dependencies": {"minecraft": "1.21"}}))
        for path, body in overrides.items():
            zf.writestr(path, body)
    web.files["/test.mrpack"] = out.getvalue()


def test_update(web, pack, tmp_path):
    publish(web, {"mods/a-1.jar": b"a1", "mods/b.jar": b"b"},
            {"overrides/config/edited": "v1", "overrides/config/plain": "v1", "overrides/config/gone": "x"})
    first = packs.latest(pack)
    packs.install(pack, first)
    game_dir = tmp_path / "test"
    assert packs.latest(pack)["version"] == packs.installed("test")["version"]

    (game_dir / "config/edited").write_text("mine")
    (game_dir / "mods/user.jar").write_text("user mod")
    publish(web, {"mods/a-2.jar": b"a2", "mods/b.jar": b"b"},
            {"overrides/config/edited": "v2", "overrides/config/plain": "v2",
             "client-overrides/config/plain": "client"})
    second = packs.latest(pack)
    assert second["version"] != first["version"]
    packs.install(pack, second)

    assert {p.name for p in (game_dir / "mods").iterdir()} == {"a-2.jar", "b.jar", "user.jar"}
    assert (game_dir / "config/edited").read_text() == "mine"
    assert (game_dir / "config/plain").read_text() == "client"
    assert not (game_dir / "config/gone").exists()


def test_failed_update_keeps_old_version(web, pack, tmp_path):
    publish(web, {"mods/a-1.jar": b"a1"}, {})
    packs.install(pack, packs.latest(pack))
    before = packs.installed("test")
    publish(web, {"mods/a-2.jar": b"a2", "mods/c.jar": b"c"}, {})
    del web.files["/mods/c.jar"]
    with pytest.raises(OSError):
        packs.install(pack, packs.latest(pack))
    assert packs.installed("test") == before
    assert [p.name for p in (tmp_path / "test/mods").iterdir()] == ["a-1.jar"]


def test_server_only_files_are_skipped(web, pack, tmp_path):
    publish(web, {"mods/server.jar": b"s"}, {}, env={"client": "unsupported", "server": "required"})
    packs.install(pack, packs.latest(pack))
    assert not (tmp_path / "test/mods").exists()


@pytest.mark.parametrize("path", ["../evil", "/etc/evil", "a/../../evil", "C:/evil", "..\\evil", ""])
def test_unsafe_paths(path):
    with pytest.raises(packs.PackError):
        packs._safe(path)


def test_catalog(web):
    url = f"http://127.0.0.1:{web.server_port}/catalog.json"
    web.files["/catalog.json"] = (Path(__file__).parent.parent / "catalog.example.json").read_bytes()
    assert len(packs.load_catalog(url)) == 2
    web.files["/catalog.json"] = json.dumps({"packs": [{"id": "../x", "name": "x", "url": "http://x"}]}).encode()
    with pytest.raises(packs.PackError):
        packs.load_catalog(url)


def test_modrinth_prefers_newest_minecraft_release(monkeypatch):
    def version(name, game_version, date, kind="release"):
        return {"id": name, "version_number": name, "version_type": kind, "game_versions": [game_version],
                "date_published": date, "files": [
                    {"filename": "p.mrpack", "primary": True, "url": "", "hashes": {"sha512": ""}}]}

    class Response:
        raise_for_status = staticmethod(lambda: None)
        json = staticmethod(lambda: [
            version("alpha", "26.4", "2026-04", "alpha"), version("backport", "1.20.1", "2026-03"),
            version("wanted", "1.21.11", "2026-02"), version("older", "1.21.9", "2026-01")])

    monkeypatch.setattr(packs.http, "get", lambda *a, **k: Response)
    assert packs.latest({"name": "p", "modrinth": "p"})["version"] == "wanted"
    assert packs.latest({"name": "p", "modrinth": "p", "game_version": "1.20.1"})["version"] == "backport"


def test_accounts(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts, "FILE", tmp_path / "accounts.json")
    account = accounts.offline("Notch")
    assert account["uuid"] == "b50ad385-829d-3141-a216-7e7d7539ba7f"  # what a vanilla server computes
    accounts.add(account)
    accounts.add(account)
    assert accounts.load() == [account]
    assert accounts.ready(account, "") == account
    accounts.remove(account["id"])
    assert accounts.load() == []
    with pytest.raises(accounts.LoginError):
        accounts.offline("no spaces")


def test_logs(tmp_path, monkeypatch):
    game_dir = tmp_path / "game"
    (game_dir / "logs").mkdir(parents=True)
    (game_dir / "logs/latest.log").write_text("hello")
    (game_dir / "crash-reports").mkdir()
    old = game_dir / "crash-reports/crash-2026-01-01_10.00.00-client.txt"
    new = game_dir / "crash-reports/crash-2026-02-01_10.00.00-client.txt"
    old.write_text("old")
    new.write_text("new")
    import os
    os.utime(old, (1_000_000, 1_000_000))
    os.utime(new, (2_000_000, 2_000_000))
    latest = logs.latest_log(game_dir)
    assert latest.read_text() == "hello"
    assert logs.latest_crash_report(game_dir) == new
    assert logs.latest_crash_report(tmp_path / "empty") is None

    sent = {}

    class Response:
        ok = True
        @staticmethod
        def raise_for_status():
            pass

        @staticmethod
        def json():
            return {"success": True, "url": "https://mclo.gs/abc"}

    def post(url, data=None, timeout=None):
        sent.update(url=url, data=data)
        return Response()

    monkeypatch.setattr(logs.http, "post", post)
    assert logs.upload("hello") == "https://mclo.gs/abc"
    assert sent == {"url": logs.MCLOGS_API, "data": {"content": "hello"}}


def test_patch_runs(tmp_path, monkeypatch):
    from hexlauncher import __main__ as entry

    marker = tmp_path / "marker"
    patch = tmp_path / "patch.py"
    patch.write_text(f"from pathlib import Path\nPath({str(marker)!r}).write_text('ok')\n")
    monkeypatch.setattr(entry, "patch_file", lambda: patch)
    entry.run_patch()
    assert marker.read_text() == "ok"

    monkeypatch.setattr(entry.sys, "platform", "linux")
    monkeypatch.setattr(entry, "run_patch", lambda: pytest.fail("should not run outside Windows"))
    entry.start_patch()


def test_clean_env():
    env = {
        "LD_PRELOAD": "/home/deck/.local/share/Steam/ubuntu12_32/gameoverlayrenderer.so:/opt/mangohud/lib.so",
        "LD_LIBRARY_PATH": "/home/deck/.local/share/Steam/ubuntu12_64:/tmp/_MEI1234:/usr/lib",
        "PATH": "/usr/bin",
    }
    cleaned = game.clean_env(env)
    assert cleaned["LD_PRELOAD"] == "/opt/mangohud/lib.so"
    assert cleaned["LD_LIBRARY_PATH"] == "/usr/lib"
    assert cleaned["PATH"] == "/usr/bin"
    assert game.clean_env({"LD_PRELOAD": "/home/deck/.steam/root/x.so"}) == {}


def test_read_output():
    lines = ['<log4j:Event logger="a" timestamp="1" level="INFO" thread="main">\n',
             "  <log4j:Message><![CDATA[Hello]]></log4j:Message>\n", "</log4j:Event>\n", "plain\n"]
    assert list(game.read_output(lines)) == ["[main/INFO] Hello", "plain"]
