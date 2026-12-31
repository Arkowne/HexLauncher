"""Offline and Microsoft accounts. Either kind works without the other."""
import hashlib
import re
import threading
import time
import uuid

import requests
from minecraft_launcher_lib import microsoft_account as msa

from .config import DATA, TIMEOUT, http, read_json, write_json

FILE = DATA / "accounts.json"
MS_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
SCOPE = "XboxLive.signin offline_access"


class LoginError(Exception):
    pass


def load() -> list[dict]:
    return read_json(FILE, [])


def add(account: dict) -> None:
    write_json(FILE, [a for a in load() if a["id"] != account["id"]] + [account])


def remove(account_id: str) -> None:
    write_json(FILE, [a for a in load() if a["id"] != account_id])


# --- Offline -----------------------------------------------------------------

def offline(name: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", name):
        raise LoginError("The name must be 3 to 16 letters, digits or underscores.")
    # Same UUID as an offline-mode server computes, so player data stays consistent.
    digest = hashlib.md5(f"OfflinePlayer:{name}".encode()).digest()
    player_uuid = str(uuid.UUID(bytes=digest, version=3))
    return {"id": f"offline:{name}", "type": "offline", "name": name, "uuid": player_uuid, "token": "0"}


# --- Microsoft (device code flow: the user types a short code in a browser) ----

def start_login(client_id: str) -> dict:
    data = http.post(f"{MS_URL}/devicecode", data={"client_id": client_id, "scope": SCOPE}, timeout=TIMEOUT).json()
    if "device_code" not in data:
        raise LoginError(data.get("error_description", "Microsoft refused the login request."))
    return data


def finish_login(client_id: str, flow: dict, cancelled: threading.Event) -> dict | None:
    """Wait until the user has entered the code. Returns None if cancelled."""
    interval = flow.get("interval", 5)
    deadline = time.time() + flow["expires_in"]
    while time.time() < deadline:
        if cancelled.wait(interval):
            return None
        data = _token({
            "client_id": client_id,
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "device_code": flow["device_code"],
        })
        if "access_token" in data:
            return _minecraft_account(data)
        if data.get("error") == "slow_down":
            interval += 5
        elif data.get("error") != "authorization_pending":
            raise LoginError(data.get("error_description", "Login failed."))
    raise LoginError("The login code expired, please try again.")


def ready(account: dict, client_id: str) -> dict:
    """Return the account with a usable token, refreshing it when needed."""
    if account["type"] == "offline" or account["expires"] > time.time() + 600:
        return account
    try:
        data = _token({
            "client_id": client_id,
            "grant_type": "refresh_token",
            "refresh_token": account["refresh_token"],
            "scope": SCOPE,
        })
        if "access_token" not in data:
            raise LoginError(f"The session of {account['name']} expired, please add the account again.")
        account = _minecraft_account(data)
    except requests.ConnectionError:
        return account  # no internet: singleplayer still works with the old token
    add(account)
    return account


def _token(params: dict) -> dict:
    return http.post(f"{MS_URL}/token", data=params, timeout=TIMEOUT).json()


def _minecraft_account(ms: dict) -> dict:
    xbl = msa.authenticate_with_xbl(ms["access_token"])
    xsts = msa.authenticate_with_xsts(xbl["Token"])
    if "Token" not in xsts:
        raise LoginError({
            2148916233: "This Microsoft account has no Xbox profile. Create one on xbox.com first.",
            2148916238: "This is a child account: an adult must add it to a Microsoft family first.",
        }.get(xsts.get("XErr"), f"Xbox login failed (error {xsts.get('XErr')})."))
    mc = msa.authenticate_with_minecraft(xbl["DisplayClaims"]["xui"][0]["uhs"], xsts["Token"])
    if "access_token" not in mc:
        raise LoginError("This client ID is not approved by Mojang for the Minecraft API (see README).")
    profile = msa.get_profile(mc["access_token"])
    if "id" not in profile:
        raise LoginError("This Microsoft account does not own Minecraft: Java Edition.")
    return {
        "id": f"microsoft:{profile['id']}",
        "type": "microsoft",
        "name": profile["name"],
        "uuid": profile["id"],
        "token": mc["access_token"],
        "expires": time.time() + mc.get("expires_in", 86400),
        "refresh_token": ms["refresh_token"],
    }
