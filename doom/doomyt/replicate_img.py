"""Paint AI scenes with FLUX schnell on Replicate (~$0.003 per image, a few seconds each).

Used instead of SDXL on Kaggle when REPLICATE_API_TOKEN is set (in the environment or /root/doom/.env)."""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

API = "https://api.replicate.com/v1"
MODEL = os.environ.get("SCENE_MODEL", "black-forest-labs/flux-schnell")


def load_env(path: Path):
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def token() -> str:
    return os.environ.get("REPLICATE_API_TOKEN", "").strip()


def configured() -> bool:
    return bool(token())


def _check(r):
    if r.status_code >= 400:
        hint = {401: "The API token is wrong.", 402: "Add credit/billing on replicate.com.",
                429: "Rate limited."}.get(r.status_code, "")
        raise RuntimeError(f"Replicate {r.status_code}: {r.text[:300]} {hint}".strip())
    return r.json()


def _paint_one(prompt: str, seed: int, aspect: str, out: Path, timeout=300):
    h = {"Authorization": f"Bearer {token()}", "Content-Type": "application/json", "Prefer": "wait=60"}
    inp = {"prompt": prompt, "aspect_ratio": aspect, "seed": seed, "num_outputs": 1,
           "output_format": "png", "go_fast": True, "megapixels": "1"}
    for attempt in range(4):
        r = requests.post(f"{API}/models/{MODEL}/predictions", headers=h, data=json.dumps({"input": inp}), timeout=120)
        if r.status_code == 429:           # low-credit accounts get a small burst limit
            time.sleep(10 * (attempt + 1))
            continue
        p = _check(r)
        break
    else:
        raise RuntimeError("Replicate kept rate-limiting.")
    t0 = time.time()
    while p.get("status") not in ("succeeded", "failed", "canceled"):
        if time.time() - t0 > timeout:
            raise RuntimeError("Timed out waiting for Replicate.")
        time.sleep(2)
        p = _check(requests.get(p["urls"]["get"], headers=h, timeout=60))
    if p["status"] != "succeeded":
        raise RuntimeError(f"{p['status']}: {p.get('error')}")
    o = p.get("output")
    url = o[0] if isinstance(o, list) else o
    if not url:
        raise RuntimeError("No image returned (safety filter?).")
    img = requests.get(url, timeout=120)
    img.raise_for_status()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(img.content)


def paint(scenes, style: str, vertical: bool, workers: int = 2) -> int:
    """Paint every AiImage in `scenes` to its .path. Returns how many succeeded; failures are printed."""
    aspect = "9:16" if vertical else "16:9"

    def job(a):
        for attempt in range(4):           # Replicate sometimes fails a prediction for no reason; retry
            try:
                _paint_one(f"{a.prompt}, {style}", a.seed, aspect, a.path)
                print(f"        painted {a.id}: {a.prompt[:70]}", flush=True)
                return True
            except Exception as e:  # after the last try the scene falls back to Kaggle or a plain background
                err = e
                time.sleep(5 * (attempt + 1))
        print(f"        ! {a.id} failed: {err}", flush=True)
        return False

    with ThreadPoolExecutor(workers) as ex:
        return sum(ex.map(job, scenes))
