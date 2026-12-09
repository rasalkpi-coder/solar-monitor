"""Sungrow iSolarCloud -> data.json

Usage:
  python scripts/sungrow.py init   # one time: exchange the authorization code for tokens
  python scripts/sungrow.py update # scheduled: refresh tokens, fetch plants, write data.json

Secrets come from environment variables (GitHub Secrets). Tokens are stored
encrypted in tokens.enc because the refresh token changes after every use.
data.json is public, so it contains no customer names or addresses.
"""
import asyncio
import base64
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

from cryptography.fernet import Fernet, InvalidToken
from pysolarcloud import Auth, Server
from pysolarcloud.plants import Plants

TOKEN_FILE = "tokens.enc"
DATA_FILE = "data.json"
REDIRECT_URI = "https://rasalkpi-coder.github.io/solar-monitor/callback.html"


def env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"ERROR: GitHub Secret / variable '{name}' is missing or empty.")
    return value


def fernet():
    passphrase = env("SUNGROW_TOKEN_PASSPHRASE").encode()
    key = hashlib.pbkdf2_hmac("sha256", passphrase, b"solar-monitor-v1", 200_000, dklen=32)
    return Fernet(base64.urlsafe_b64encode(key))


def save_tokens(tokens):
    with open(TOKEN_FILE, "wb") as f:
        f.write(fernet().encrypt(json.dumps(tokens).encode()))


def load_tokens():
    if not os.path.exists(TOKEN_FILE):
        sys.exit("ERROR: tokens.enc not found. Run the 'Sungrow first authorization' workflow first.")
    try:
        with open(TOKEN_FILE, "rb") as f:
            return json.loads(fernet().decrypt(f.read()))
    except InvalidToken:
        sys.exit("ERROR: could not decrypt tokens.enc. Is SUNGROW_TOKEN_PASSPHRASE the same as before?")


def make_auth():
    return Auth(Server.International, env("SUNGROW_APPKEY"), env("SUNGROW_SECRET"), env("SUNGROW_APP_ID"))


async def do_init():
    code = env("SUNGROW_AUTH_CODE")
    async with make_auth() as auth:
        await auth.async_authorize(code, REDIRECT_URI)
        save_tokens(auth.tokens)
    print("OK: authorization succeeded and tokens were saved (encrypted).")


def to_number(point, kind):
    """Return the value as kW (power) or kWh (energy)."""
    if not point or point.get("value") in (None, ""):
        return None
    try:
        value = float(point["value"])
    except (TypeError, ValueError):
        return None
    unit = (point.get("unit") or "").strip()
    if kind == "power":
        factor = {"W": 0.001, "kW": 1, "MW": 1000}.get(unit, 1)
    else:
        factor = {"Wh": 0.001, "kWh": 1, "MWh": 1000}.get(unit, 1)
    return round(value * factor, 3)


async def do_update():
    tokens = load_tokens()
    async with make_auth() as auth:
        auth.tokens = tokens
        try:
            api = Plants(auth)
            plants = await api.async_get_plants()
            ids = sorted(str(p["ps_id"]) for p in plants)
            realtime = await api.async_get_realtime_data(ids, measure_points=["power", "daily_yield", "total_yield"]) if ids else {}
        finally:
            # The refresh token is single use: always save the newest tokens.
            if auth.tokens:
                save_tokens(auth.tokens)

    rows = []
    for index, ps_id in enumerate(ids, start=1):
        point = realtime.get(ps_id, {})
        rows.append(
            {
                "name": f"Plant {index}",
                "power_kw": to_number(point.get("power"), "power"),
                "today_kwh": to_number(point.get("daily_yield"), "energy"),
                "total_kwh": to_number(point.get("total_yield"), "energy"),
            }
        )

    total_power = round(sum(r["power_kw"] or 0 for r in rows), 3)
    data = {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "brand": "Sungrow",
        "power_kw": total_power,
        "plants": rows,
    }
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"OK: {len(rows)} plants written to {DATA_FILE}")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "init":
        asyncio.run(do_init())
    elif mode == "update":
        asyncio.run(do_update())
    else:
        sys.exit("Usage: sungrow.py [init|update]")
