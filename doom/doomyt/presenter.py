"""Run the presenter job on Kaggle's free GPU via the Kaggle CLI: upload voice -> run -> download.

Setup once: kaggle.com -> Settings -> API -> "Create New Token" -> save kaggle.json to ~/.kaggle/kaggle.json
(chmod 600). Your Kaggle account must be phone-verified for GPU + Internet.
"""
import json
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KERNEL_SRC = ROOT / "kaggle" / "presenter_kernel.py"
DATASET, KERNEL = "doom-presenter-input", "doom-presenter"


def _kaggle_bin() -> str:
    local = ROOT / ".venv" / "bin" / "kaggle"
    return str(local) if local.exists() else (shutil.which("kaggle") or "kaggle")


def username() -> str | None:
    if os.environ.get("KAGGLE_USERNAME"):
        return os.environ["KAGGLE_USERNAME"]
    for p in [Path.home() / ".kaggle" / "kaggle.json", Path.home() / ".config" / "kaggle" / "kaggle.json"]:
        if p.exists():
            return json.loads(p.read_text()).get("username")
    return None


def configured() -> bool:
    return username() is not None and bool(shutil.which("kaggle") or (ROOT / ".venv/bin/kaggle").exists())


def _k(*args, check=True) -> str:
    r = subprocess.run([_kaggle_bin(), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"kaggle {' '.join(args)} failed:\n{r.stdout}\n{r.stderr}")
    return (r.stdout + r.stderr).strip()


def run(out: Path, host: Path, job: dict, scenes: list, timeout_min: int = 180) -> None:
    """One GPU job: render `scenes` (AiImage list) with SDXL and, if job["presenter"], the talking presenter.

    Scenes are saved to each AiImage.path (cache); presenter.mp4 goes into `out`."""
    user = username()
    work = out / "_kaggle"
    ds, kd, dl = work / "dataset", work / "kernel", work / "download"
    for d in (ds, kd, dl):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    job_id = uuid.uuid4().hex[:12]
    if job.get("presenter"):
        shutil.copy(out / "voice.wav", ds / "voice.wav")
        if host.exists():
            shutil.copy(host, ds / "host.png")
    (ds / "job.json").write_text(json.dumps({**job, "job_id": job_id, "scenes": [
        {"id": a.id, "prompt": a.prompt, "seed": a.seed, "w": job["scene_w"], "h": job["scene_h"]}
        for a in scenes]}, indent=1))
    (ds / "dataset-metadata.json").write_text(json.dumps({
        "title": DATASET, "id": f"{user}/{DATASET}", "licenses": [{"name": "CC0-1.0"}]}))

    print(f"      uploading job to a private Kaggle dataset ({len(scenes)} scenes, "
          f"presenter {'yes' if job.get('presenter') else 'no'})...")
    exists = "ready" in _k("datasets", "status", f"{user}/{DATASET}", check=False).lower()
    if exists:
        _k("datasets", "version", "-p", str(ds), "-m", f"job {job_id}", "--dir-mode", "zip")
    else:
        _k("datasets", "create", "-p", str(ds), "--dir-mode", "zip")
    for _ in range(60):  # wait until the new version is processed
        time.sleep(10)
        if "ready" in _k("datasets", "status", f"{user}/{DATASET}", check=False).lower():
            break

    shutil.copy(KERNEL_SRC, kd / "presenter_kernel.py")
    (kd / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{user}/{KERNEL}", "title": KERNEL, "code_file": "presenter_kernel.py",
        "language": "python", "kernel_type": "script", "is_private": True,
        "enable_gpu": True, "enable_internet": True,
        "dataset_sources": [f"{user}/{DATASET}"], "competition_sources": [], "kernel_sources": []}))
    print("      starting the GPU job on Kaggle (T4)...")
    _k("kernels", "push", "-p", str(kd), "--accelerator", "NvidiaTeslaT4")

    start, last = time.time(), ""
    time.sleep(30)
    while True:
        st = _k("kernels", "status", f"{user}/{KERNEL}", check=False)
        m = (re.search(r"status \"?(?:\w+Status\.)?(\w+)", st)
             or re.search(r"(complete|error|running|queued|cancel\w*)", st, re.I))
        state = m.group(1).lower() if m else st[-80:]
        mins = (time.time() - start) / 60
        if state != last:
            print(f"      [{mins:5.1f} min] {state}", flush=True)
            last = state
        if any(k in state for k in ("complete", "error", "cancel")):
            break
        if mins > timeout_min:
            raise SystemExit(f"Kaggle job still running after {timeout_min} min. "
                             f"Later: python make.py presenter {out.relative_to(ROOT)}")
        time.sleep(60)

    _k("kernels", "output", f"{user}/{KERNEL}", "-p", str(dl), "-o", check=False)
    (out / "kaggle_log.txt").write_text(_k("kernels", "logs", f"{user}/{KERNEL}", check=False))
    got = json.loads((dl / "job.json").read_text()) if (dl / "job.json").exists() else {}
    if got.get("job_id") != job_id:
        raise SystemExit("Kaggle returned output for a different job (dataset not updated yet?). Run it again.")
    for a in scenes:
        got_png = dl / "scenes" / f"{a.id}.png"
        if got_png.exists():
            shutil.copy(got_png, a.path)
        else:
            print(f"      ! scene {a.id} missing from Kaggle output")
    if not host.exists() and (dl / "host.png").exists():
        host.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(dl / "host.png", host)
        print(f"      new host face saved to {host.relative_to(ROOT)} (reused for every episode)")
    if "complete" not in state:
        raise SystemExit(f"Kaggle job ended with '{state}'. Log: {(out / 'kaggle_log.txt').relative_to(ROOT)} "
                         f"(also https://www.kaggle.com/code/{user}/{KERNEL})")
    if not job.get("presenter"):
        shutil.rmtree(work, ignore_errors=True)
        return
    shutil.copy(dl / "presenter.mp4", out / "presenter.mp4")
    shutil.rmtree(work, ignore_errors=True)
