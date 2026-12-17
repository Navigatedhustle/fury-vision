import httpx, os
from pathlib import Path

origin = "http://127.0.0.1:" + os.getenv("PORT", "8787")


def headers(role="worker"):
    return {
        "Origin": origin,
        "Authorization": "Bearer " + Path("state/" + role).read_text().strip(),
    }


client = httpx.Client(base_url=origin, headers=headers(), trust_env=False, timeout=30)


def post(path, body):
    r = client.post(path, json=body)
    r.raise_for_status()
    return r.json()


def get(path="/api/state"):
    r = client.get(path)
    r.raise_for_status()
    return r.json()
