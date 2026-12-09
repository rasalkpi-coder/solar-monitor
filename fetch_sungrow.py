import json
import os
from datetime import datetime, timezone
import requests

APP_KEY = os.environ["SUNGROW_APPKEY"]
APP_SECRET = os.environ["SUNGROW_SECRET"]
AUTH_CODE = os.environ["SUNGROW_AUTH_CODE"]

# আপনার পোর্টালের ডকুমেন্টেশন অনুযায়ী সঠিক অঞ্চলের বেস URL ও endpoint বসান
BASE_URL = "https://gateway.isolarcloud.com.hk"
TOKEN_URL = f"{BASE_URL}/openapi/api/getAccessToken"
PLANTS_URL = f"{BASE_URL}/openapi/api/getPowerStationList"

headers = {
    "Content-Type": "application/json",
    "appkey": APP_KEY,
}

# ১. Authorization code দিয়ে access token নেওয়া
token_payload = {
    "appkey": APP_KEY,
    "secretKey": APP_SECRET,
    "grant_type": "authorization_code",
    "code": AUTH_CODE,
}
token_res = requests.post(TOKEN_URL, json=token_payload, headers=headers, timeout=30)
token_data = token_res.json()

access_token = (
    token_data.get("access_token")
    or token_data.get("result_data", {}).get("access_token")
)

# ২. টোকেন পেলে প্ল্যান্টের ডাটা আনা (না পেলে ডকুমেন্টেশন অনুযায়ী endpoint/field মিলিয়ে নিতে হবে)
power_kw = 0
if access_token:
    plant_headers = {**headers, "Authorization": f"Bearer {access_token}"}
    plant_res = requests.post(PLANTS_URL, json={}, headers=plant_headers, timeout=30)
    plant_json = plant_res.json()
    plants = plant_json.get("result_data", {}).get("pageList", [])
    if plants:
        first_plant = plants[0]
        raw_power = first_plant.get("curr_power") or first_plant.get("total_cap") or 0
        power_kw = round(float(raw_power), 2)

output = {
    "updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    "power_kw": power_kw,
    "token_status": "ok" if access_token else "check_endpoint_or_code",
}

with open("data.json", "w", encoding="utf-8") as f:
    json.dump(output, f, ensure_ascii=False, indent=2)
