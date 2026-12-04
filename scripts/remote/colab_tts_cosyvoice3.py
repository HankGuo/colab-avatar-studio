#!/usr/bin/env python3
"""
Remote Colab L4+ runner: Stage 2 - Voice Cloning via FunAudioLLM/Fun-CosyVoice3-0.5B-2512 (Apache 2.0).
100% aligned with official FunAudioLLM/CosyVoice `example.py` (`cosyvoice3_example`) & `requirements.txt`.

Key upgrades:
- Runs inside its own uv `--system-site-packages` venv (/content/venv_cosyvoice3) with pinned
  `transformers==4.51.3`, so it NEVER conflicts with Wan 2.2 or MuseTalk 1.5 on the same warm L4 session.
- Applies gentle high-pass + FFT denoise + loudness normalization to the reference voice clip on Colab
  so office hum/background noise is minimized before voice cloning.
- Splits scripts cleanly at sentence boundaries (max 75 chars on 。！？!?；;) so CosyVoice3 never
  chops awkwardly mid-sentence at enumeration commas.
- Uses exact official CosyVoice 3 prompt prefixes (`You are a helpful assistant.<|endofprompt|>`,
  `You are a helpful assistant. 请用四川话表达。<|endofprompt|>`, etc.) + float32 LLM alignment.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

os.environ["MPLBACKEND"] = "Agg"

REPO_DIR = Path("/content/CosyVoice")
VENV_DIR = Path("/content/venv_cosyvoice3")
VENV_PY = VENV_DIR / "bin" / "python"
READY_FLAG = Path("/content/.cosyvoice3_ready")


def run(cmd, cwd=None, env=None):
    merged = os.environ.copy()
    merged["MPLBACKEND"] = "Agg"
    if env:
        merged.update(env)
    print(f"[remote] $ {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=cwd, env=merged, check=True)


def ensure_env():
    if READY_FLAG.exists() and REPO_DIR.exists() and VENV_PY.exists():
        print("[remote] Fun-CosyVoice 3 environment already ready.", flush=True)
        return

    if not REPO_DIR.exists():
        run(["git", "clone", "--recursive", "https://github.com/FunAudioLLM/CosyVoice.git", str(REPO_DIR)])

    subprocess.run(["apt-get", "update", "-qq"], check=False)
    subprocess.run(["apt-get", "install", "-y", "-qq", "ffmpeg", "sox", "libsox-dev"], check=False)

    if not shutil.which("uv"):
        run([sys.executable, "-m", "pip", "install", "-q", "uv"])

    # Inherit Colab's preinstalled CUDA PyTorch; isolate transformers==4.51.3 inside venv_cosyvoice3
    if not VENV_PY.exists():
        run(["uv", "venv", str(VENV_DIR), "--system-site-packages", "--python", sys.executable])

    core_pkgs = [
        "conformer",
        "cn2an",
        "cython",
        "diffusers",
        "einops",
        "gdown",
        "huggingface_hub",
        "hydra-core",
        "HyperPyYAML",
        "inflect",
        "librosa",
        "lightning",
        "modelscope",
        "omegaconf",
        "onnxruntime",
        "openai-whisper",
        "protobuf",
        "pyarrow",
        "pypinyin",
        "pyworld",
        "rich",
        "scipy",
        "soundfile",
        "tiktoken",
        "torchaudio",
        "transformers==4.51.3",
        "wget",
        "x-transformers",
    ]
    run(["uv", "pip", "install", "--python", str(VENV_PY), *core_pkgs])
    subprocess.run(["uv", "pip", "install", "--python", str(VENV_PY), "wetext"], check=False)

    # Pre-flight import smoke test
    smoke = (
        "import sys; sys.path.insert(0, '/content/CosyVoice'); sys.path.insert(0, '/content/CosyVoice/third_party/Matcha-TTS'); "
        "import torch, transformers; from cosyvoice.cli.cosyvoice import AutoModel; "
        "print(f'[smoke] CosyVoice3 OK | torch={torch.__version__} transformers={transformers.__version__}')"
    )
    run([str(VENV_PY), "-c", smoke])
    READY_FLAG.write_text("ok", encoding="utf-8")


def run_tts_in_venv():
    worker_code = r'''
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/content/CosyVoice")
sys.path.insert(0, "/content/CosyVoice/third_party/Matcha-TTS")

import torch
import torchaudio
from huggingface_hub import snapshot_download
from cosyvoice.cli.cosyvoice import AutoModel


def split_text_sentences(text: str, max_chars: int = 75):
    """Split on full sentence boundaries so CosyVoice3 never chops mid-clause."""
    text = re.sub(r"\r\n?", "\n", text).strip()
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    chunks = []
    for para in paragraphs:
        sentences = [s.strip() for s in re.split(r"(?<=[。！？!?；;])", para) if s.strip()]
        buf = ""
        for sent in sentences:
            if len(buf) + len(sent) <= max_chars:
                buf += sent
            else:
                if buf:
                    chunks.append(buf)
                if len(sent) > max_chars:
                    # Only split on commas if a single sentence exceeds max_chars
                    parts = [p.strip() for p in re.split(r"(?<=[，,])", sent) if p.strip()]
                    sub = ""
                    for p in parts:
                        if len(sub) + len(p) <= max_chars:
                            sub += p
                        else:
                            if sub:
                                chunks.append(sub)
                            sub = p
                    buf = sub
                else:
                    buf = sent
        if buf:
            chunks.append(buf)
    return chunks


ref_audio_raw = os.environ["REF_AUDIO_PATH"]
ref_text = os.environ.get("REF_TEXT", "").strip()
tts_text_file = os.environ["TTS_TEXT_FILE"]
instruct_text = os.environ.get("INSTRUCT_TEXT", "").strip()
style_mode = os.environ.get("STYLE_MODE", "mandarin").strip().lower()
denoise_ref = os.environ.get("DENOISE_REF", "1") == "1"
output_wav = os.environ["OUTPUT_WAV"]
model_id = os.environ.get("MODEL_ID", "FunAudioLLM/Fun-CosyVoice3-0.5B-2512")

# Clean & denoise reference voice clip to 16kHz mono wav (max 18s)
ref_16k = "/content/ref_16k.wav"
af_chain = "highpass=f=80,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11" if denoise_ref else "loudnorm=I=-16:TP=-1.5:LRA=11"
subprocess.run(
    ["ffmpeg", "-y", "-i", ref_audio_raw, "-af", af_chain, "-ac", "1", "-ar", "16000", "-t", "18", ref_16k],
    check=True,
)

full_text = Path(tts_text_file).read_text(encoding="utf-8").strip()
chunks = split_text_sentences(full_text, max_chars=75)
print(f"[tts] Script length={len(full_text)} chars -> {len(chunks)} natural sentence chunk(s)", flush=True)

local_model_dir = Path("/content/pretrained_models/Fun-CosyVoice3-0.5B")
if not local_model_dir.exists():
    print(f"[tts] Downloading weights from Hugging Face: {model_id}...", flush=True)
    snapshot_download(repo_id=model_id, local_dir=str(local_model_dir))

print("[tts] Loading Fun-CosyVoice 3 model onto GPU...", flush=True)
cosyvoice = AutoModel(model_dir=str(local_model_dir), fp16=False)
if hasattr(cosyvoice, "model") and hasattr(cosyvoice.model, "llm"):
    cosyvoice.model.llm.float()
sr = cosyvoice.sample_rate
pause = torch.zeros((1, int(sr * 0.16)))

prompt_prefix = "You are a helpful assistant.<|endofprompt|>"
waveforms = []
for idx, chunk in enumerate(chunks, 1):
    print(f"[tts] Synthesizing chunk {idx}/{len(chunks)}: {chunk[:36]}...", flush=True)
    if instruct_text:
        inst = instruct_text
        if "<|endofprompt|>" not in inst:
            inst = f"You are a helpful assistant. {inst}<|endofprompt|>"
        gen = cosyvoice.inference_instruct2(chunk, inst, ref_16k, stream=False)
    elif style_mode in ("english", "japanese", "cross_lingual") or not ref_text:
        gen = cosyvoice.inference_cross_lingual(f"{prompt_prefix}{chunk}", ref_16k, stream=False)
    else:
        p_text = ref_text if "<|endofprompt|>" in ref_text else f"{prompt_prefix}{ref_text}"
        gen = cosyvoice.inference_zero_shot(chunk, p_text, ref_16k, stream=False)

    parts = [item["tts_speech"].cpu() for item in gen]
    if parts:
        waveforms.append(torch.cat(parts, dim=1))
        if idx < len(chunks):
            waveforms.append(pause)

if not waveforms:
    raise RuntimeError("No audio was generated by Fun-CosyVoice 3.")

final_wav = torch.cat(waveforms, dim=1)
torchaudio.save(output_wav, final_wav, sr)
dur_sec = final_wav.shape[1] / sr
print(f"[tts] Saved {output_wav} (duration={dur_sec:.1f}s, sr={sr}Hz)", flush=True)
'''
    worker_file = Path("/content/_cosyvoice3_worker.py")
    worker_file.write_text(worker_code, encoding="utf-8")
    run([str(VENV_PY), "-u", str(worker_file)])


def main():
    ensure_env()
    run_tts_in_venv()


if __name__ == "__main__":
    main()
