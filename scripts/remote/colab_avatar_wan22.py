#!/usr/bin/env python3
"""
Remote Colab L4+ runner: Stage 3B - Portrait Photo -> Seamless Looping Avatar Video
100% aligned with official Hugging Face `diffusers` WanImageToVideoPipeline & Wan-AI/Wan2.2-TI2V-5B-Diffusers (Apache 2.0).

Key design choices:
- Runs inside its own uv `--system-site-packages` venv (/content/venv_wan22) so its diffusers/transformers
  versions NEVER conflict with CosyVoice3 or MuseTalk 1.5 on the same warm L4 session.
- Uses `WanImageToVideoPipeline` (confirmed via diffusers source: Wan2.2-TI2V-5B uses expand_timesteps=True
  and first_frame_mask inside WanImageToVideoPipeline.__call__(image=...)).
- Aligns height/width to `pipe.vae_scale_factor_spatial * pipe.transformer.config.patch_size[1]` (32 for Wan2.2-VAE).
- Uses `enable_model_cpu_offload()` on 22.5GB L4 and full CUDA placement on >=35GB (A100/G4).
- Exports clean 25fps Ping-Pong seamless loop via GPU NVENC (fallback libx264).
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

os.environ["MPLBACKEND"] = "Agg"

VENV_DIR = Path("/content/venv_wan22")
VENV_PY = VENV_DIR / "bin" / "python"
READY_FLAG = Path("/content/.wan22_ready")


def run(cmd, env=None):
    merged = os.environ.copy()
    merged["MPLBACKEND"] = "Agg"
    if env:
        merged.update(env)
    print(f"[remote] $ {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, env=merged, check=True)


def ensure_env():
    if READY_FLAG.exists() and VENV_PY.exists():
        print("[remote] Wan2.2-TI2V-5B environment already ready.", flush=True)
        return

    if not shutil.which("uv"):
        run([sys.executable, "-m", "pip", "install", "-q", "uv"])

    # Inherit Colab's preinstalled CUDA PyTorch without re-downloading 2GB torch
    if not VENV_PY.exists():
        run(["uv", "venv", str(VENV_DIR), "--system-site-packages", "--python", sys.executable])

    run([
        "uv", "pip", "install", "--python", str(VENV_PY), "-U",
        "diffusers>=0.35.0",
        "transformers>=4.49.0",
        "accelerate",
        "safetensors",
        "sentencepiece",
        "protobuf",
        "ftfy",
        "imageio[ffmpeg]",
        "Pillow",
    ])

    # Pre-flight smoke check verifying WanImageToVideoPipeline & AutoencoderKLWan exist
    smoke = (
        "import torch; from diffusers import AutoencoderKLWan, WanImageToVideoPipeline; "
        "print(f'[smoke] Wan2.2 OK | torch={torch.__version__} cuda={torch.cuda.is_available()}')"
    )
    run([str(VENV_PY), "-c", smoke])
    READY_FLAG.write_text("ok", encoding="utf-8")


def run_generation_in_venv():
    worker_code = r'''
import os
import subprocess
import torch
from PIL import Image, ImageOps
from diffusers import AutoencoderKLWan, WanImageToVideoPipeline
from diffusers.utils import export_to_video

input_image = os.environ["INPUT_IMAGE"]
output_mp4 = os.environ["OUTPUT_MP4"]
prompt = os.environ["PROMPT"]
orientation = os.environ.get("ORIENTATION", "portrait")
num_frames = int(os.environ.get("NUM_FRAMES", "81"))
steps = int(os.environ.get("STEPS", "35"))
guidance = float(os.environ.get("GUIDANCE_SCALE", "5.0"))
model_id = os.environ.get("MODEL_ID", "Wan-AI/Wan2.2-TI2V-5B-Diffusers")

print(f"[avatar] Loading {model_id} with WanImageToVideoPipeline...", flush=True)
vae = AutoencoderKLWan.from_pretrained(model_id, subfolder="vae", torch_dtype=torch.float32)
pipe = WanImageToVideoPipeline.from_pretrained(model_id, vae=vae, torch_dtype=torch.bfloat16)

vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
is_14b = "14B" in model_id.upper()
# Keep UMT5-XXL + DiT + float32 720p VAE decode safe: only keep all components resident on >=70GB (A100-80G/G4-96G).
# On 22.5GB L4 and 40GB A100, model_cpu_offload frees ~20GB before VAE decode with minimal latency overhead.
full_cuda_threshold = 70.0
if vram_gb >= full_cuda_threshold:
    print(f"[avatar] High-VRAM GPU ({vram_gb:.1f}GB): keeping full pipeline on CUDA.", flush=True)
    pipe.to("cuda")
else:
    print(f"[avatar] {vram_gb:.1f}GB GPU detected: enabling model_cpu_offload.", flush=True)
    pipe.enable_model_cpu_offload()

if hasattr(pipe.vae, "enable_tiling"):
    pipe.vae.enable_tiling()
    print("[avatar] Enabled VAE tiling for safe 720p decoding.", flush=True)
if hasattr(pipe.vae, "enable_slicing"):
    pipe.vae.enable_slicing()

# Align dimensions strictly to Wan2.2 spatial modulus (vae_scale_factor_spatial * patch_size)
mod_value = pipe.vae_scale_factor_spatial * pipe.transformer.config.patch_size[1]
if orientation == "landscape":
    raw_w, raw_h = (832, 480) if (is_14b and vram_gb < 35.0) else (1280, 704)
else:
    raw_w, raw_h = (480, 832) if (is_14b and vram_gb < 35.0) else (704, 1280)
width = (raw_w // mod_value) * mod_value
height = (raw_h // mod_value) * mod_value

img = Image.open(input_image).convert("RGB")
img = ImageOps.exif_transpose(img)
cond_image = ImageOps.fit(img, (width, height), method=Image.Resampling.LANCZOS)

neg_prompt = (
    "色调艳丽，过曝，静态僵硬，细节模糊，字幕，文字，水印，畸形手，多余手指，"
    "面部扭曲，人物变形，画面闪烁，剧烈晃动，背景乱动，镜头移动，最差质量，低质量"
)
print(f"[avatar] Generating {num_frames} frames at {width}x{height} ({steps} steps)...", flush=True)
call_kwargs = dict(
    image=cond_image,
    prompt=prompt,
    negative_prompt=neg_prompt,
    height=height,
    width=width,
    num_frames=num_frames,
    num_inference_steps=steps,
    guidance_scale=guidance,
)
if getattr(pipe.config, "boundary_ratio", None) is not None:
    call_kwargs["guidance_scale_2"] = guidance
frames = pipe(**call_kwargs).frames[0]

raw_mp4 = "/content/wan22_raw.mp4"
export_to_video(frames, raw_mp4, fps=16 if is_14b else 24)

print("[avatar] Encoding seamless Ping-Pong 25fps loop...", flush=True)
filter_complex = (
    "[0:v]fps=25,setpts=PTS-STARTPTS[fwd];"
    "[0:v]fps=25,reverse,trim=start_frame=1,setpts=PTS-STARTPTS[rev];"
    "[fwd][rev]concat=n=2:v=1:a=0,format=yuv420p[v]"
)
nv_cmd = [
    "ffmpeg", "-y", "-i", raw_mp4,
    "-filter_complex", filter_complex, "-map", "[v]",
    "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "18", "-movflags", "+faststart",
    output_mp4,
]
res = subprocess.run(nv_cmd, capture_output=True, text=True)
if res.returncode != 0:
    print("[avatar] h264_nvenc unavailable; falling back to libx264.", flush=True)
    subprocess.run([
        "ffmpeg", "-y", "-i", raw_mp4,
        "-filter_complex", filter_complex, "-map", "[v]",
        "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-movflags", "+faststart",
        output_mp4,
    ], check=True)

print(f"[avatar] Done -> {output_mp4}", flush=True)
'''
    worker_file = Path("/content/_wan22_worker.py")
    worker_file.write_text(worker_code, encoding="utf-8")
    run(
        [str(VENV_PY), "-u", str(worker_file)],
        env={"PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"},
    )


def main():
    ensure_env()
    run_generation_in_venv()


if __name__ == "__main__":
    main()
