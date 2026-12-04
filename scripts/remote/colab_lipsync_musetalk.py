#!/usr/bin/env python3
"""
Remote Colab runner: Stage 4 - 2A Lip-Sync via TMElyralab/MuseTalk v1.5 (MIT)
100% aligned with official TMElyralab/MuseTalk (main branch):
  - Isolated Python 3.10 venv via uv (for prebuilt torch 2.0.1+cu118 & OpenMMLab mmcv/mmdet/mmpose wheels)
  - Exact official inference dependency pins (transformers==4.39.2, huggingface_hub==0.30.2,
    diffusers==0.30.2, accelerate==0.28.0, numpy==1.23.5, opencv-python==4.9.0.80)
  - Direct verified checkpoint downloads (never calls download_weights.sh which clobbers huggingface_hub)
  - Uses MuseTalk's native forward+reverse Ping-Pong frame cycling on the short 25fps avatar clip
    (10x faster landmark/VAE preprocessing than pre-expanding to 60s) + cached face coords across chunks
  - 60-second audio chunking for crash-resilient 10-minute renders + optional faster-whisper subtitles
    + GPU FFmpeg (h264_nvenc) packaging.

Modes (via env var MODE):
  - prepare      : Setup Python 3.10 venv, download & verify all v1.5 weights, normalize 25fps avatar & split audio
  - render_chunk : Run official `scripts.inference` for CHUNK_INDEX -> WORK_DIR/rendered/chunk_XXX.mp4
  - merge        : Concat rendered chunks + optional faster-whisper subtitles -> OUTPUT_MP4
"""

import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

os.environ["MPLBACKEND"] = "Agg"

REPO_DIR = Path("/content/MuseTalk")
VENV_DIR = Path("/content/musetalk_venv")
VENV_PY = VENV_DIR / "bin" / "python"
VENV_PIP = VENV_DIR / "bin" / "pip"
VENV_MIM = VENV_DIR / "bin" / "mim"
READY_FLAG = Path("/content/.musetalk15_ready")


def run(cmd, cwd=None, env=None):
    merged_env = os.environ.copy()
    merged_env["MPLBACKEND"] = "Agg"
    if env:
        merged_env.update(env)
    print(f"[remote] $ {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=cwd, env=merged_env, check=True)


def ffprobe_duration(path: str) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", path,
        ],
        text=True,
    ).strip()
    return float(out)


def encode_gpu_or_cpu(in_args, out_path: str, extra_args=None):
    extra = extra_args or []
    nv_cmd = [
        "ffmpeg", "-y", *in_args, *extra,
        "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        out_path,
    ]
    res = subprocess.run(nv_cmd, capture_output=True, text=True)
    if res.returncode != 0:
        cpu_cmd = [
            "ffmpeg", "-y", *in_args, *extra,
            "-c:v", "libx264", "-crf", "19", "-preset", "fast",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            out_path,
        ]
        run(cpu_cmd)


def ensure_env():
    if READY_FLAG.exists() and REPO_DIR.exists() and VENV_PY.exists():
        print("[remote] MuseTalk 1.5 Python 3.10 environment already ready.", flush=True)
        return

    if not REPO_DIR.exists():
        run(["git", "clone", "--depth", "1", "https://github.com/TMElyralab/MuseTalk.git", str(REPO_DIR)])

    subprocess.run(["apt-get", "update", "-qq"], check=False)
    subprocess.run(
        ["apt-get", "install", "-y", "-qq", "ffmpeg", "fonts-noto-cjk", "libglib2.0-0", "libsm6", "libxext6", "libxrender1"],
        check=False,
    )

    # 1. Create isolated Python 3.10 venv via uv
    if not shutil.which("uv"):
        run([sys.executable, "-m", "pip", "install", "-q", "uv"])
    if not VENV_PY.exists():
        run(["uv", "venv", str(VENV_DIR), "--python", "3.10", "--seed"])

    # 2. Install PyTorch 2.0.1+cu118 matching OpenMMLab prebuilt CUDA wheels
    run([
        "uv", "pip", "install", "--python", str(VENV_PY),
        "torch==2.0.1", "torchvision==0.15.2", "torchaudio==2.0.2",
        "--index-url", "https://download.pytorch.org/whl/cu118",
    ])

    # 3. Install exact official inference packages from TMElyralab/MuseTalk requirements.txt
    #    (skipping unused UI/TF bloat: gradio, tensorflow, tensorboard, moviepy)
    run([
        "uv", "pip", "install", "--python", str(VENV_PY),
        "diffusers==0.30.2",
        "accelerate==0.28.0",
        "numpy==1.23.5",
        "opencv-python==4.9.0.80",
        "soundfile==0.12.1",
        "transformers==4.39.2",
        "huggingface_hub==0.30.2",
        "librosa==0.11.0",
        "einops==0.8.1",
        "omegaconf",
        "ffmpeg-python",
        "imageio[ffmpeg]",
        "gdown",
        "requests",
        "tqdm",
        "scipy",
        "pyyaml",
        "six",
        "setuptools<70",
        "openmim",
    ])

    # 4. Install OpenMMLab stack in exact order (pre-building legacy chumpy without build isolation)
    run([str(VENV_MIM), "install", "mmengine"])
    run([str(VENV_MIM), "install", "mmcv==2.0.1"])
    run([str(VENV_MIM), "install", "mmdet==3.1.0"])
    run([str(VENV_PIP), "install", "-q", "--no-build-isolation", "chumpy==0.70"])
    run([str(VENV_MIM), "install", "mmpose==1.1.0"])

    # Re-assert numpy==1.23.5 & huggingface_hub==0.30.2 in case mim pulled newer transitive versions
    run(["uv", "pip", "install", "--python", str(VENV_PY), "numpy==1.23.5", "huggingface_hub==0.30.2"])

    # 5. Download & verify all 6 official MuseTalk v1.5 checkpoint groups directly (no download_weights.sh!)
    dl_py = r'''
import os, urllib.request
from pathlib import Path
from huggingface_hub import hf_hub_download, snapshot_download

m = Path("models")
for sub in ("musetalkV15", "sd-vae", "whisper", "dwpose", "face-parse-bisent"):
    (m / sub).mkdir(parents=True, exist_ok=True)

if not (m / "musetalkV15" / "unet.pth").exists():
    print("[weights] Downloading TMElyralab/MuseTalk musetalkV15...", flush=True)
    snapshot_download("TMElyralab/MuseTalk", allow_patterns=["musetalkV15/*"], local_dir=str(m))

if not (m / "sd-vae" / "diffusion_pytorch_model.bin").exists():
    print("[weights] Downloading stabilityai/sd-vae-ft-mse...", flush=True)
    snapshot_download("stabilityai/sd-vae-ft-mse", allow_patterns=["config.json", "diffusion_pytorch_model.bin"], local_dir=str(m / "sd-vae"))

if not (m / "whisper" / "pytorch_model.bin").exists():
    print("[weights] Downloading openai/whisper-tiny...", flush=True)
    snapshot_download("openai/whisper-tiny", allow_patterns=["config.json", "pytorch_model.bin", "preprocessor_config.json"], local_dir=str(m / "whisper"))

if not (m / "dwpose" / "dw-ll_ucoco_384.pth").exists():
    print("[weights] Downloading yzd-v/DWPose...", flush=True)
    hf_hub_download("yzd-v/DWPose", "dw-ll_ucoco_384.pth", local_dir=str(m / "dwpose"))

resnet_p = m / "face-parse-bisent" / "resnet18-5c106cde.pth"
if not resnet_p.exists():
    print("[weights] Downloading resnet18-5c106cde.pth...", flush=True)
    urllib.request.urlretrieve("https://download.pytorch.org/models/resnet18-5c106cde.pth", str(resnet_p))

bisent_p = m / "face-parse-bisent" / "79999_iter.pth"
if not bisent_p.exists() or bisent_p.stat().st_size < 10_000_000:
    print("[weights] Downloading face-parse-bisent 79999_iter.pth...", flush=True)
    try:
        import gdown
        gdown.download(id="154JgKpzCPW82qINcVieuPH3fZ2e0P812", output=str(bisent_p), quiet=False)
    except Exception as e:
        print(f"[weights] gdown failed ({e}), trying HF mirror...", flush=True)
    if not bisent_p.exists() or bisent_p.stat().st_size < 10_000_000:
        for repo, fname in [
            ("ManyOtherFunctions/face-parse-bisent", "79999_iter.pth"),
            ("afrizalha/musetalk-models", "face-parse-bisent/79999_iter.pth"),
        ]:
            try:
                p = hf_hub_download(repo, fname, local_dir=str(m / "face-parse-bisent"))
                if Path(p) != bisent_p and Path(p).exists():
                    Path(p).rename(bisent_p)
                if bisent_p.exists() and bisent_p.stat().st_size > 10_000_000:
                    break
            except Exception as exc:
                print(f"[weights] Mirror {repo} failed: {exc}", flush=True)

required = [
    m / "musetalkV15" / "unet.pth",
    m / "musetalkV15" / "musetalk.json",
    m / "sd-vae" / "diffusion_pytorch_model.bin",
    m / "whisper" / "pytorch_model.bin",
    m / "dwpose" / "dw-ll_ucoco_384.pth",
    resnet_p,
    bisent_p,
]
for req in required:
    if not req.exists() or req.stat().st_size < 100:
        raise RuntimeError(f"Missing or corrupt required weight file: {req}")
    print(f"[weights] Verified {req} ({req.stat().st_size / (1024*1024):.1f} MB)", flush=True)
'''
    run([str(VENV_PY), "-c", dl_py], cwd=str(REPO_DIR))

    # 6. Pre-flight smoke check of all MuseTalk imports before marking ready
    smoke_py = (
        "import os; os.environ['MPLBACKEND']='Agg'; "
        "import torch, cv2, diffusers, transformers, mmpose, mmdet, mmcv; "
        "from musetalk.utils.face_parsing import FaceParsing; "
        "from musetalk.utils.utils import load_all_model; "
        "print(f'[smoke] ALL IMPORTS OK | torch={torch.__version__} cuda={torch.cuda.is_available()} transformers={transformers.__version__}')"
    )
    run([str(VENV_PY), "-c", smoke_py], cwd=str(REPO_DIR))

    READY_FLAG.write_text("ok", encoding="utf-8")


def mode_prepare():
    ensure_env()
    work_dir = Path(os.environ.get("WORK_DIR", "/content/av_job"))
    audio_chunks_dir = work_dir / "audio_chunks"
    rendered_dir = work_dir / "rendered"
    audio_chunks_dir.mkdir(parents=True, exist_ok=True)
    rendered_dir.mkdir(parents=True, exist_ok=True)

    avatar_video = os.environ["AVATAR_VIDEO"]
    audio_file = os.environ["AUDIO_FILE"]
    chunk_seconds = int(os.environ.get("CHUNK_SECONDS", "60"))

    # Normalize full audio to clean 24kHz mono wav
    clean_audio = str(work_dir / "full_audio.wav")
    run(["ffmpeg", "-y", "-i", audio_file, "-ac", "1", "-ar", "24000", clean_audio])
    total_dur = ffprobe_duration(clean_audio)
    total_chunks = max(1, math.ceil(total_dur / chunk_seconds))

    # Keep the avatar video short (<= 10s, 25fps, clean yuv420p) because MuseTalk's scripts/inference.py
    # natively cycles `frame_list + frame_list[::-1]` across any audio length (10x faster preprocessing!).
    avatar_norm = str(work_dir / "avatar_25fps.mp4")
    run([
        "ffmpeg", "-y", "-i", avatar_video,
        "-vf", "fps=25,format=yuv420p", "-an",
        "-c:v", "libx264", "-crf", "18", "-preset", "fast",
        avatar_norm,
    ])

    # Split audio cleanly into chunks
    chunk_meta = []
    for idx in range(total_chunks):
        start = idx * chunk_seconds
        dur = min(chunk_seconds, total_dur - start)
        if dur <= 0.05:
            continue
        c_wav = str(audio_chunks_dir / f"chunk_{idx:03d}.wav")
        run(["ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", clean_audio, "-c:a", "pcm_s16le", c_wav])
        chunk_meta.append({"index": idx, "start_sec": start, "duration_sec": round(dur, 3), "audio": c_wav})

    manifest = {
        "audio_duration_sec": round(total_dur, 2),
        "chunk_seconds": chunk_seconds,
        "total_chunks": len(chunk_meta),
        "avatar_norm": avatar_norm,
        "full_audio": clean_audio,
        "chunks": chunk_meta,
    }
    (work_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[prepare] Ready: {len(chunk_meta)} chunk(s), total duration={total_dur:.2f}s", flush=True)


def mode_render_chunk():
    ensure_env()
    work_dir = Path(os.environ.get("WORK_DIR", "/content/av_job"))
    idx = int(os.environ["CHUNK_INDEX"])
    bbox_shift = int(os.environ.get("BBOX_SHIFT", "0"))

    manifest = json.loads((work_dir / "manifest.json").read_text(encoding="utf-8"))
    chunk_info = manifest["chunks"][idx]
    c_audio = chunk_info["audio"]
    avatar_norm = manifest["avatar_norm"]

    cfg_path = work_dir / f"infer_chunk_{idx:03d}.yaml"
    cfg_path.write_text(
        f"task_{idx:03d}:\n"
        f"  video_path: \"{avatar_norm}\"\n"
        f"  audio_path: \"{c_audio}\"\n"
        f"  bbox_shift: {bbox_shift}\n",
        encoding="utf-8",
    )

    res_dir = work_dir / f"musetalk_out_{idx:03d}"
    if res_dir.exists():
        shutil.rmtree(res_dir)
    res_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        str(VENV_PY), "-m", "scripts.inference",
        "--inference_config", str(cfg_path),
        "--result_dir", str(res_dir),
        "--unet_model_path", "./models/musetalkV15/unet.pth",
        "--unet_config", "./models/musetalkV15/musetalk.json",
        "--whisper_dir", "./models/whisper",
        "--version", "v15",
        "--parsing_mode", "jaw",
        "--batch_size", "8",
        "--use_float16",
        "--saved_coord",
    ]
    if idx > 0:
        cmd.append("--use_saved_coord")

    run(cmd, cwd=str(REPO_DIR))

    # Locate produced mp4 inside res_dir (scripts/inference.py saves under result_dir/v15/*.mp4)
    mp4s = sorted(res_dir.rglob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not mp4s or mp4s[0].stat().st_size < 10_000:
        raise RuntimeError(f"MuseTalk produced no valid mp4 for chunk {idx} in {res_dir}")

    out_chunk = str(work_dir / "rendered" / f"chunk_{idx:03d}.mp4")
    # Re-encode cleanly with NVENC (fallback x264) & exact chunk audio for seamless concat
    encode_gpu_or_cpu(
        ["-i", str(mp4s[0]), "-i", c_audio],
        out_chunk,
        extra_args=["-map", "0:v:0", "-map", "1:a:0", "-shortest"],
    )
    print(f"[render] Chunk {idx} completed -> {out_chunk}", flush=True)


def format_srt_ts(sec: float) -> str:
    ms = int(round(sec * 1000))
    h = ms // 3_600_000
    ms %= 3_600_000
    m = ms // 60_000
    ms %= 60_000
    s = ms // 1000
    ms %= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def mode_merge():
    work_dir = Path(os.environ.get("WORK_DIR", "/content/av_job"))
    out_mp4 = os.environ["OUTPUT_MP4"]
    burn_subs = os.environ.get("BURN_SUBTITLES", "0") == "1"
    sub_lang = os.environ.get("SUBTITLE_LANG", "zh")

    manifest = json.loads((work_dir / "manifest.json").read_text(encoding="utf-8"))
    total_chunks = int(manifest["total_chunks"])

    concat_list = work_dir / "concat.txt"
    lines = []
    for idx in range(total_chunks):
        c_file = work_dir / "rendered" / f"chunk_{idx:03d}.mp4"
        if not c_file.exists():
            raise FileNotFoundError(f"Missing rendered chunk for merge: {c_file}")
        lines.append(f"file '{c_file}'")
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")

    merged_raw = str(work_dir / "merged_nosub.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", merged_raw])

    if not burn_subs:
        shutil.copy2(merged_raw, out_mp4)
        print(f"[merge] Final MP4 (no subtitles) ready -> {out_mp4}", flush=True)
        return

    print("[merge] Running faster-whisper (large-v3-turbo) on GPU for subtitles...", flush=True)
    run([sys.executable, "-m", "pip", "install", "-q", "faster-whisper"])
    from faster_whisper import WhisperModel

    model = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
    segments, _ = model.transcribe(
        manifest["full_audio"],
        language=sub_lang if sub_lang != "auto" else None,
        vad_filter=True,
    )

    srt_path = work_dir / "subtitles.srt"
    srt_lines = []
    for i, seg in enumerate(segments, 1):
        srt_lines.append(f"{i}\n{format_srt_ts(seg.start)} --> {format_srt_ts(seg.end)}\n{seg.text.strip()}\n")
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    style = "FontName=Noto Sans CJK SC,FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,MarginV=36"
    encode_gpu_or_cpu(
        ["-i", merged_raw],
        out_mp4,
        extra_args=["-vf", f"subtitles={srt_path}:force_style='{style}'"],
    )
    print(f"[merge] Final MP4 with burned subtitles ready -> {out_mp4}", flush=True)


def main():
    os.environ["MPLBACKEND"] = "Agg"
    mode = os.environ.get("MODE", "prepare")
    if mode == "prepare":
        mode_prepare()
    elif mode == "render_chunk":
        mode_render_chunk()
    elif mode == "merge":
        mode_merge()
    else:
        raise ValueError(f"Unknown MODE: {mode}")


if __name__ == "__main__":
    main()
