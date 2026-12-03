"""Kaggle GPU job for one video:
  1. SDXL: the host face (only if host.png isn't given) and the AI scene images listed in job.json
  2. SadTalker: voice.wav + host.png -> presenter.mp4 (talking head)  [if job.json "presenter" is true]

Runs as a Kaggle script with GPU (T4) + Internet on. Input: a dataset with job.json, voice.wav and
optionally host.png. Outputs in /kaggle/working: scenes/<id>.png, host.png, presenter.mp4, job.json.
You can also paste this whole file into a Kaggle notebook cell and run it.
"""
import gc
import glob
import json
import os
import shutil
import subprocess
from pathlib import Path

WORK = Path("/kaggle/working")
TMP = Path("/kaggle/tmp")
SAD = TMP / "SadTalker"
SIZE = 256          # SadTalker face size: 256 is faster; 512 is sharper but about 3x slower
ENHANCE = True      # GFPGAN face restoration: sharper face, slower
STEPS = 28          # SDXL steps per image (about 20-30 s each on a T4)


def sh(cmd: str):
    print("$", cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True)


def find_input() -> Path:
    jobs = glob.glob("/kaggle/input/**/job.json", recursive=True)
    if not jobs:
        raise SystemExit("No job.json found in the attached dataset.")
    return Path(jobs[0]).parent


def sdxl_images(job: dict, host_out: Path | None):
    """Generate the host face (if host_out) and every scene in job["scenes"] with SDXL base 1.0."""
    scenes = job.get("scenes", [])
    if not scenes and host_out is None:
        return
    import torch
    from diffusers import AutoencoderKL, DPMSolverMultistepScheduler, StableDiffusionXLPipeline
    vae = AutoencoderKL.from_pretrained("madebyollin/sdxl-vae-fp16-fix", torch_dtype=torch.float16)
    pipe = StableDiffusionXLPipeline.from_pretrained(
        "stabilityai/stable-diffusion-xl-base-1.0", vae=vae, torch_dtype=torch.float16, variant="fp16"
    ).to("cuda")
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(pipe.scheduler.config, use_karras_sigmas=True)
    gen = lambda s: torch.Generator("cuda").manual_seed(s)  # noqa: E731
    if host_out is not None:
        print("Generating the host face...", flush=True)
        pipe(prompt=job["host_prompt"],
             negative_prompt="cartoon, illustration, text, watermark, hands, sunglasses, hat, profile view, "
                             "blurry, deformed face, extra people, open mouth",
             width=1024, height=1024, num_inference_steps=30, guidance_scale=6.0,
             generator=gen(7)).images[0].save(host_out)
    out_dir = WORK / "scenes"
    out_dir.mkdir(exist_ok=True)
    neg = job.get("scene_negative", "")
    for i, s in enumerate(scenes, 1):
        print(f"Scene {i}/{len(scenes)}: {s['prompt'][:90]}", flush=True)
        img = pipe(prompt=f"{s['prompt']}, {job.get('scene_style', '')}", negative_prompt=neg,
                   width=s["w"], height=s["h"], num_inference_steps=STEPS, guidance_scale=6.5,
                   generator=gen(s["seed"])).images[0]
        img.save(out_dir / f"{s['id']}.png")
    del pipe, vae
    gc.collect()
    torch.cuda.empty_cache()


PY = TMP / "st" / "bin" / "python"   # isolated Python 3.10 just for SadTalker (Kaggle's Python is too new)


def install_sadtalker():
    """SadTalker needs 2023-era packages, so it gets its own Python 3.10 env (via uv) with pinned versions."""
    TMP.mkdir(parents=True, exist_ok=True)
    if not SAD.exists():
        sh(f"git clone --depth 1 https://github.com/OpenTalker/SadTalker {SAD}")
    if not PY.exists():
        sh("pip install -q uv")
        sh(f"uv venv {PY.parent.parent} --python 3.10 --seed")
    uv = f"uv pip install --python {PY} -q"
    sh(f"{uv} torch==2.1.2 torchvision==0.16.2 torchaudio==2.1.2 --index-url https://download.pytorch.org/whl/cu121")
    sh(f"{uv} 'setuptools<70' wheel numpy==1.23.5 cython")
    sh(f"{uv} --no-build-isolation basicsr==1.4.2")      # its setup.py imports torch
    sh(f"{uv} face_alignment==1.3.5 imageio==2.19.3 imageio-ffmpeg==0.4.7 librosa==0.9.2 numba resampy==0.3.1 "
       "pydub==0.25.1 scipy kornia==0.6.8 tqdm yacs==0.1.8 pyyaml joblib==1.1.0 scikit-image==0.19.3 "
       "facexlib==0.3.0 gfpgan==1.3.8 av safetensors numpy==1.23.5 'setuptools<70'")
    if not shutil.which("ffmpeg"):
        exe = subprocess.run([str(PY), "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"],
                             capture_output=True, text=True).stdout.strip()
        sh(f"ln -sf {exe} /usr/local/bin/ffmpeg")
    if not (SAD / "checkpoints").exists():
        sh(f"cd {SAD} && bash scripts/download_models.sh")


def presenter(src: Path, host: Path):
    install_sadtalker()
    res = TMP / "result"
    shutil.rmtree(res, ignore_errors=True)
    cmd = (f"cd {SAD} && {PY} inference.py --driven_audio {src / 'voice.wav'} --source_image {host} "
           f"--result_dir {res} --preprocess crop --size {SIZE} --expression_scale 1.1")
    if ENHANCE:
        cmd += " --enhancer gfpgan"
    sh(cmd)
    vids = sorted(res.rglob("*.mp4"), key=os.path.getmtime)
    if not vids:
        raise SystemExit("SadTalker produced no video.")
    shutil.copy(vids[-1], WORK / "presenter.mp4")


def main():
    src = find_input()
    job = json.loads((src / "job.json").read_text())
    print("job:", job["job_id"], "| scenes:", len(job.get("scenes", [])), "| presenter:", job.get("presenter"))
    (WORK / "job.json").write_text(json.dumps({"job_id": job["job_id"]}))  # first, so partial results still count
    given = src / "host.png"
    need_host = job.get("presenter") and not given.exists()
    sdxl_images(job, WORK / "host.png" if need_host else None)
    if given.exists():
        shutil.copy(given, WORK / "host.png")
    if job.get("presenter"):
        presenter(src, WORK / "host.png")
    print("Done.")


main()
