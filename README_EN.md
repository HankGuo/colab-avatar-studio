<div align="center">

# 🎬 Colab Avatar Studio — Open-Source AI Digital Human Agent Skill

**Zero local GPU required (macOS / Windows / Linux). Turn idle Google AI Pro / Google Colab L4 & A100 GPUs into a cloud-based AI Digital Human, Voice Cloning & Lip-Sync Talking-Head pipeline — orchestrated by any AI Agent.**

[简体中文](./README.md) · [English](./README_EN.md) · [Deep Architecture & License Reference (CN)](./references/architecture-and-models.md) · [llms.txt](./llms.txt)

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)
[![Agent Skills Standard](https://img.shields.io/badge/Agent_Skill-Cross--Agent_Compatible-blue.svg)](#1-minute-cross-platform--cross-agent-install)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%E2%80%933.15_Stdlib_Only-3776AB.svg)](#prerequisites)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Windows%20%7C%20Linux-lightgrey.svg)](#1-minute-cross-platform--cross-agent-install)
[![Colab GPU](https://img.shields.io/badge/Google_Colab-L4_%7C_A100_Warm_Session-F9AB00.svg)](#google-colab-gpu-tiers--live-benchmark)

</div>

## Revise one scene, keep the other language versions

Already have approved talking-head clips? Use `python3 scripts/studio.py course lesson.json` to review source and translation changes before assembling an offline mini-course. This works with local clips or completed pipeline jobs. Search captions, switch language at the same chapter and hand the clips to Video Studio with a hash-matched edit list. Unchanged language masters can be reused without remuxing.

[Try the offline fixture and inspect the manifest](references/course.md). Local packaging needs FFmpeg and ffprobe, not a Colab session. This is not automated translation or a hosted LMS.

## Plan first. Resume only the changed stages.

Use authorized local files. This command reads them locally and returns a JSON plan without installing the CLI, creating folders or contacting Colab.

```sh
python3 scripts/studio.py pipeline --job-id episode01 --resume --dry-run \
  --avatar-video loop.mp4 --ref-audio sample.wav --script episode.txt
```

Check the upload list before removing `--dry-run`: remote jobs can incur charges and transfer source media and text. A matching `--job-id` enables checkpoints. `--resume` verifies inputs, worker code and local outputs with SHA-256. An unchanged final file needs no VM, including no shutdown; check previously running sessions separately. Changing only subtitles can reuse rendered chunks but still requires preparation and merge. Existing size-only caches are ignored. Do not run the same job or VM concurrently. [How this works](references/recovery.md).


---

## ⚡ TL;DR Quick Facts

> **What it is**: `colab-avatar-studio` is an MIT-licensed, open-source **AI Digital Human Agent Skill** (a Colab-backed **open-source HeyGen / D-ID alternative**) that orchestrates idle **Google AI Pro / Google Colab L4 & A100 GPUs** via `google-colab-cli` to automate **voice cloning + dynamic avatar loops + lip-sync + subtitles** with zero local GPU required.

| Attribute | Verified Specification (`2026-12`) |
| :--- | :--- |
| **Primary Use Cases** | Open-source AI Digital Human, Talking-Head Video Automation, Multilingual Creator Channels, Colab-backed HeyGen / D-ID Alternative |
| **Default Open-Source Stack** | `Wan-AI/Wan2.2-TI2V-5B-Diffusers` + `FunAudioLLM/Fun-CosyVoice3-0.5B-2512` + `TMElyralab/MuseTalk` v1.5 + `faster-whisper` |
| **License** | MIT for this repository only. Check each downloaded component and asset separately. |
| **Local System** | **Zero local GPU**; pure Python 3.9–3.15 stdlib on **macOS (Apple Silicon / Intel), Windows, and Linux** |
| **Cloud GPU & Benchmark** | Google Colab **`L4`** default, manual switch to **`A100`** on `HTTP 503`; verified `A100-40GB` cold-start + 3m 31s full render = **`6.20 CU`** |
| **Compatible AI Agents** | Open **Agent Skills** standard: **Antigravity, Claude Code, Codex CLI, Cursor, Windsurf, WorkBuddy, CodeBuddy** |

---

## ✨ Why This Skill Exists

Many developers and creators subscribe to **Google AI Pro** (or Colab Pro / Pay-As-You-Go) and never touch the **Google Colab L4 / A100 GPU compute** bundled with their plan. Meanwhile, commercial SaaS talking-head tools charge steep monthly fees, and manually wiring open-source models inside Colab notebooks usually ends in **Python dependency collisions, WebSocket disconnects, silent hangs, or accidental non-commercial license violations**.

**`colab-avatar-studio`** packages the entire talking-head production pipeline into a **pure Python stdlib, cross-platform, cross-Agent Skill**:

| Dimension | Commercial SaaS (HeyGen / D-ID) & Manual Notebooks | **`colab-avatar-studio`** |
| :--- | :--- | :--- |
| **Local Hardware** | Needs 24GB+ local GPU or noisy fans | **Cloud generation uses no local GPU; optional course packaging runs locally** — runs on any Mac, Windows, or Linux laptop |
| **Asset privacy** | Uploaded to vendor | Local library; selected assets and text are uploaded to Colab for processing. The session stays warm by default. |
| **Dependency Isolation** | `diffusers` / `transformers` / `mmcv` break each other | **3 isolated `uv` venvs on one warm VM** (Py3.13 + Py3.13 + Py3.10), zero conflicts |
| **Rights review** | Check platform terms | Check model weights, components and likeness consent before use. |
| **Long-Video Resilience** | One disconnect ruins a 10-minute render | **60-second local checkpointed chunks** + 3-layer decoupled timeouts |
| **Compute Cost Guard** | Re-queuing every step or forgetting to shut down | **Single warm-session reuse** + live CU burn-rate report + **human-confirmed shutdown** |

---

## 🏗️ End-to-End Architecture

```mermaid
flowchart LR
    subgraph Local["💻 Local Private Studio (macOS / Windows / Linux · Zero GPU)"]
        V["01_voices/<br/>10-15s Voice Memo + Transcript"]
        A["02_avatars/<br/>Portrait / Reusable Motion Loop"]
        S["03_scripts/<br/>Approved Script (≤10 min)"]
        O["04_outputs/<br/>Cloned WAV + Final MP4"]
        C["05_tmp_chunks/<br/>60s Resumable Chunk Cache"]
    end

    subgraph Agent["🤖 Any AI Agent Host<br/>Antigravity / Claude Code / Codex / Cursor / WorkBuddy"]
        CLI["scripts/studio.py<br/>Pure Python 3 Stdlib Orchestrator"]
    end

    subgraph Colab["☁️ Single Warm Google Colab VM (L4 / A100)"]
        E1["venv_wan22 (Py3.13)<br/>Wan2.2-TI2V-5B / I2V-A14B<br/>Apache 2.0"]
        E2["venv_cosyvoice3 (Py3.13)<br/>Fun-CosyVoice 3-0.5B<br/>Apache 2.0"]
        E3["musetalk_venv (Py3.10)<br/>MuseTalk 1.5 + faster-whisper<br/>MIT"]
    end

    V & A & S --> CLI
    CLI -->|Upload portrait| E1
    E1 -->|25fps Ping-Pong loop| A
    CLI -->|Upload voice + script| E2
    E2 -->|Full narration WAV| O
    CLI -->|Upload loop + audio| E3
    E3 -->|60s chunks downloaded| C
    E3 -->|GPU-encoded MP4| O
```

---

## 🚀 1-Minute Cross-Platform & Cross-Agent Install

Follows the open **Agent Skills standard**. [`scripts/studio.py`](./scripts/studio.py) relies **exclusively on the Python 3 standard library (Python 3.9–3.15)** — zero local `pip` dependencies required for orchestration.

### macOS / Linux

```bash
# 1. Clone into your shared Agent Skills pool
git clone https://github.com/HankGuo/colab-avatar-studio.git ~/.agents/skills/colab-avatar-studio

# 2. Symlink to any Agent you use
# Claude Code
mkdir -p ~/.claude/skills && ln -s ~/.agents/skills/colab-avatar-studio ~/.claude/skills/colab-avatar-studio
# Codex CLI
mkdir -p ~/.codex/skills && ln -s ~/.agents/skills/colab-avatar-studio ~/.codex/skills/colab-avatar-studio
# Antigravity / Gemini / Cursor / WorkBuddy
mkdir -p ~/.gemini/skills && ln -s ~/.agents/skills/colab-avatar-studio ~/.gemini/skills/colab-avatar-studio
```

### Windows (PowerShell)

```powershell
git clone https://github.com/HankGuo/colab-avatar-studio.git "$HOME\.agents\skills\colab-avatar-studio"
```

### Prerequisites & Bootstrap

1. **Python 3.9+** locally (`python3` on macOS/Linux, `python` on Windows).
2. Active **Google Colab L4+** access (Google AI Pro, Colab Pro, or Pay-As-You-Go).
3. Run the cross-platform pre-flight bootstrap & sign in:

```bash
# Checks Python/uv/google-colab-cli/OAuth/CU balance & auto-installs google-colab-cli
python3 scripts/studio.py bootstrap --install

# Authenticate once in browser
colab --auth=oauth2 sessions
```

---

## 🎯 5-Step Production Workflow

Simply ask your AI Agent to **"create a digital human video with colab-avatar-studio"**. The Skill enforces clean human-in-the-loop gates (native OS voice recorder first, mandatory script confirmation, no silent T4 downgrade, human-confirmed GPU shutdown):

1. **Pre-Flight Check (`bootstrap` / `inventory`)** — verifies CLI, Google auth, CU balance, and local assets.
2. **Voice Onboarding (`open-recorder`)** — launches native **macOS Voice Memos** or **Windows Sound Recorder** alongside `01_voices/` (with a browser mic-selector fallback `record-ui` on headless/Linux).
3. **Mandatory Script Gate** — confirms exact script from pasted text, local `.txt/.md`, or Agent-drafted copy before touching any GPU.
4. **One-Shot Warm Pipeline (`pipeline`)** — runs `Wan2.2` (reusable looping avatar) → `Fun-CosyVoice 3` (voice cloning) → `MuseTalk 1.5` (60s resumable lip-sync chunks + optional `faster-whisper` subtitles) on one warm `L4` or `A100`.
5. **Review & Confirm Shutdown (`stop-all`)** — delivers local `.mp4` + live burn rate and stops the VM only when you say so.

```bash
# Full end-to-end run on one warm L4 or A100 session
python3 scripts/studio.py pipeline \
  --avatar-image ./avatar-studio/02_avatars/portrait.jpg \
  --avatar-name creator_expressive_loop \
  --motion-preset expressive \
  --ref-audio ./avatar-studio/01_voices/my_voice.wav \
  --script ./avatar-studio/03_scripts/ep01.txt \
  --style english \
  --gpu L4 \
  --job-id ep01

# Reuse the generated avatar loop for future episodes (skips Wan2.2!)
python3 scripts/studio.py pipeline \
  --avatar-video ./avatar-studio/02_avatars/creator_expressive_loop.mp4 \
  --ref-audio ./avatar-studio/01_voices/my_voice.wav \
  --script ./avatar-studio/03_scripts/ep02.txt \
  --style english \
  --subtitles --subtitle-lang en \
  --gpu L4 \
  --job-id ep02
```

---

## 🧩 Recommended Model Presets by Video Scenario

| Scenario | Motion / Avatar Layer | Voice Cloning Layer | Lip-Sync / Render Layer | Recommended GPU | License Rating | Best For |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Preset A: Daily Talking-Head Default (Built-in)** | `Wan-AI/Wan2.2-TI2V-5B-Diffusers` | `FunAudioLLM/Fun-CosyVoice3-0.5B-2512` | `TMElyralab/MuseTalk` v1.5 + `faster-whisper` | **`L4`** / **`A100`** | Review required | 90% of tech/educational creators; up to 10-min videos at minimal cost |
| **Preset B: Real-Camera 30s Loop (Max Realism)** | Record a 30s tripod clip once → place in `02_avatars/` | `Fun-CosyVoice 3-0.5B` | `MuseTalk` v1.5 | **`L4`** / **`A100`** | Review required | 100% real skin/lighting, skips I2V compute on every episode |
| **Preset C: Flagship 14B Cinematic Loop** | `Wan-AI/Wan2.2-I2V-A14B-Diffusers` (14B MoE) | `Fun-CosyVoice 3-0.5B` | `MuseTalk` v1.5 (on A100) | **`A100-80G`** / **`G4-96G`** (avatar stage) | Review required | Hero channel intros & flagship episodes via `--model-id` |
| **Preset D: Audio-Driven Full Gestures (Shorts)** | `Wan-AI/Wan2.2-S2V-14B` or `antgroup/echomimic_v3` | `Fun-CosyVoice 3-0.5B` | End-to-end native output | **`A100-80G`** / **`G4-96G`** | Review required | Expressive 15–60s hooks & promo shorts |
| **Preset E: Multilingual / Dialect Distribution** | Reuse Preset A / B loop | `Fun-CosyVoice 3-0.5B` (9 languages + 18+ Chinese dialects) | `MuseTalk` v1.5 + `faster-whisper` | **`L4`** / **`A100`** | Review required | Multi-region YouTube / Bilibili / TikTok channels in your own voice |

---

## Licensing checklist

This repository's license does not determine rights to third-party weights or assets.
Review the exact versions and their dependencies: [Wan](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B-Diffusers), [CosyVoice](https://huggingface.co/FunAudioLLM/Fun-CosyVoice3-0.5B-2512), [MuseTalk notices](https://github.com/TMElyralab/MuseTalk/issues/428), [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Verify consent for voice and likeness, and platform disclosure requirements.

---

## ⚡ Google Colab GPU Tiers & Live Benchmark

> **Historical author-reported run (`2026-12-05`)**: On a single Google Colab **`A100-40GB` (`9.59 CU/hr`)**, this exact repo generated a complete **3m 31s (`704×1280 @ 25fps`)** talking-head video from scratch — **including first-time setup of all 3 venvs and model downloads — for `6.20 CU` total** (`Wan2.2` loop: `0.80 CU`, `CosyVoice 3` narration: `0.79 CU`, `MuseTalk 1.5` 4-chunk render: `4.00 CU`). Reusing the cached avatar loop cuts subsequent episode costs dramatically.

| GPU Tier | Architecture / VRAM | Full 3-Stage Compatibility | Auto VRAM Strategy | Recommended Role |
| :--- | :--- | :--- | :--- | :--- |
| **`L4`** (Default) | Ada (`sm_89`) / 22.5 GB | ✅ **Zero-code-change** | `model_cpu_offload` + `VAE tiling` | Daily high-value creator workhorse |
| **`A100`** | Ampere (`sm_80`) / 40G or 80G | ✅ **Zero-code-change** | 40G: offload + tiling; 80G: full CUDA residency | Instant failover when `L4` returns `HTTP 503`, or fast batching |
| **`G4`** | Blackwell (`sm_120`) / 96 GB | ⚠️ Stages 1–2 native; MuseTalk caveat | Full CUDA residency for 14B models | Standalone `Wan2.2-I2V-A14B` / `S2V-14B` (`MuseTalk 1.5` pins `torch==2.0.1+cu118`, which may lack `sm_120` kernels) |
| **`T4`** | Turing (`sm_75`) / 15 GB | ❌ Blocked from silent downgrade | — | Insufficient VRAM/speed for 720p Wan2.2; never silently used |

---

## 🛠️ Production-Hardened Engineering Highlights

* **3-Layer Decoupled Timeouts**: Separates `Provision` (`COLAB_CLI_REQUEST_TIMEOUT=45`, `RETRIES=2`, `BACKOFF=5` + live streaming logs), `Idle Heartbeat` (`idle_timeout=300s` enforced by a cross-platform watchdog thread), and `Stage Wall-Clock Cap` (`wall_timeout=1800–3600s`).
* **Transparent `HTTP 503` Handling**: Surfaces Google's exact `503 Service Unavailable` capacity status immediately so you know it's GPU pool congestion (not a script bug) and can retry or switch `L4 ↔ A100` with zero code edits.
* **OOM-Safe 720p VAE Decoding**: Automatically enables `model_cpu_offload`, `vae.enable_tiling()`, and `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` on `<70GB` GPUs.
* **Cross-Platform UTF-8 Hygiene**: Forces `PYTHONUTF8=1` and UTF-8 stream decoding across Windows, macOS, and Linux so CJK scripts and Rich CLI output never crash on Windows GBK terminals.

---

## ❓ FAQ

<details>
<summary><b>1. Can I generate open-source AI digital-human videos without a local GPU (e.g., MacBook / ultrabook)?</b></summary>

Yes. Your local machine runs only a pure Python 3 stdlib orchestrator (`studio.py`). All heavy compute — **Wan2.2 image-to-video, Fun-CosyVoice 3 zero-shot voice cloning, MuseTalk 1.5 lip-sync, and FFmpeg video encoding** — runs exclusively on Google Colab L4 / A100 GPUs.

</details>

<details>
<summary><b>2. Is this pipeline safe for monetized YouTube / Bilibili / TikTok channels and commercial work?</b></summary>

Not automatically. Check the licenses for the exact weights and dependencies, use only authorized voices and likenesses, and follow disclosure rules.

</details>

<details>
<summary><b>3. Why did Google Colab return <code>HTTP 503 Service Unavailable</code> when starting a GPU?</b></summary>

`HTTP 503` simply means that GPU pool (e.g. `L4`) is temporarily at full capacity in Google's data center — not a code bug or account issue. Retry shortly or switch `--gpu L4` to `--gpu A100` with zero code changes.

</details>

<details>
<summary><b>4. Which AI Agents are supported?</b></summary>

Built to the open Agent Skills specification — works seamlessly with **Antigravity, Claude Code, Codex CLI, Cursor, Windsurf, WorkBuddy, and CodeBuddy** across macOS, Windows, and Linux.

</details>

---

## 📄 License & Community

Released under the **[MIT License](./LICENSE)** for the code in this repository.

> ### 🥓 Built & Open-Sourced by HankGuo (WeChat Official Account: **算力白肉**)
>
> If this Skill turned your idle Google Colab credits into real videos, please drop a **⭐ Star** on GitHub!
> For practical AI Agent workflows, open-source GPU cost-engineering playbooks, and real creator breakdowns, scan the QR code or search **`算力白肉`** on WeChat:
>
> <p align="center">
>   <img src="./assets/wechat_qr.jpg" width="200" alt="算力白肉 WeChat Official Account QR Code" />
>   <br />
>   <sub>Scan on WeChat or search <b>算力白肉</b></sub>
> </p>
