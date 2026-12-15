#!/usr/bin/env python3
"""
colab-avatar-studio local orchestrator (pure Python 3 standard library).

Architecture (All-L4+ Warm Session Model):
- Cloud generation uses the Colab CLI. Optional course packaging uses local FFmpeg, never a model.
- Minimum GPU tier: NVIDIA L4 (22.5GB VRAM). Also supports A100 / G4 when requested.
  Never silently downgrades to T4 or static shortcuts.
- Warm-session persistence by default: once an L4 session ('av-l4') is provisioned,
  `avatar`, `voice`, `video`, and `pipeline` all reuse that same warm VM (each model runs
  in its own isolated uv venv on the VM, so dependencies never collide) and keep it alive
  after output delivery so you never lose your GPU slot while reviewing/iterating.
- Human-confirmed shutdown: every job prints live burn rate & remaining CU and prompts to
  confirm whether to run `studio.py stop-all` (pass --auto-stop to force automatic shutdown).
"""

from __future__ import annotations

import argparse
import hashlib
import tempfile
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REMOTE_DIR = SCRIPT_DIR / "remote"
def resolve_default_studio_dir() -> Path:
    env_dir = os.environ.get("AVATAR_STUDIO_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    cwd_candidate = Path.cwd() / "avatar-studio"
    if cwd_candidate.exists():
        return cwd_candidate.resolve()
    return (Path.home() / "avatar-studio").resolve()


DEFAULT_STUDIO_DIR = resolve_default_studio_dir()
DEFAULT_GPU = "L4"
ALLOWED_GPUS = ["L4", "A100", "G4"]
DEFAULT_SESSION = "av-l4"

MOTION_PRESETS = {
    "calm": (
        "A realistic front-facing creator in a steady medium shot, completely static background, "
        "fixed tripod camera, calm relaxed posture with hands resting naturally below chest, "
        "natural blinking, subtle gentle breathing, occasional calm thoughtful nod, steady studio lighting, sharp focus"
    ),
    "chatty": (
        "A realistic front-facing creator chatting warmly with the camera in a natural medium shot, "
        "completely static background, fixed tripod camera, relaxed warm slight smile, natural blinking, "
        "subtle expressive eyebrows, gentle natural head tilt and light shoulder sway as if talking to a friend, "
        "hands stay low and never block the mouth, steady lighting, sharp focus"
    ),
    "expressive": (
        "A realistic front-facing creator speaking expressively in a natural waist-up medium shot, "
        "completely static background, fixed tripod camera, lively natural eyes and blinking, gentle rhythmic nodding, "
        "subtle small natural hand gestures strictly at chest or table level never covering the chin or mouth, "
        "steady studio lighting, sharp focus"
    ),
}

AUDIO_EXTS = {".wav", ".m4a", ".mp3", ".flac", ".ogg", ".aac"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm"}
SCRIPT_EXTS = {".txt", ".md"}

STYLE_INSTRUCT_MAP = {
    "mandarin": "",
    "sichuan": "请用四川话表达。",
    "cantonese": "请用广东话表达。",
    "shanghai": "请用上海话表达。",
    "english": "",
    "japanese": "",
    "cross_lingual": "",
}


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def find_colab_bin() -> Optional[str]:
    for name in ("colab", "colab.exe"):
        found = shutil.which(name)
        if found:
            return found

    candidates: List[Path] = [
        Path.home() / ".local" / "bin" / "colab",
        Path.home() / ".local" / "bin" / "colab.exe",
        Path(sys.executable).resolve().parent / "colab",
        Path(sys.executable).resolve().parent / "colab.exe",
        Path(sys.executable).resolve().parent / "Scripts" / "colab.exe",
    ]
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            py_root = Path(appdata) / "Python"
            if py_root.exists():
                for exe in sorted(py_root.glob("Python*/Scripts/colab.exe"), reverse=True):
                    candidates.append(exe)
        localappdata = os.environ.get("LOCALAPPDATA")
        if localappdata:
            uv_exe = Path(localappdata) / "uv" / "bin" / "colab.exe"
            candidates.append(uv_exe)

    for candidate in candidates:
        if candidate.is_file() and (os.name == "nt" or os.access(candidate, os.X_OK)):
            return str(candidate)
    return None


def run_colab(
    args: List[str],
    auth: Optional[str] = None,
    check: bool = True,
    capture: bool = True,
    timeout: Optional[int] = None,
    env: Optional[Dict[str, str]] = None,
) -> subprocess.CompletedProcess:
    colab_bin = find_colab_bin()
    if not colab_bin:
        raise RuntimeError(
            "colab CLI not found. Install via: uv tool install google-colab-cli"
        )
    cmd = [colab_bin]
    if auth:
        cmd.extend(["--auth", auth])
    cmd.extend(args)
    run_env = os.environ.copy()
    run_env.setdefault("PYTHONUTF8", "1")
    if env:
        run_env.update(env)
    return subprocess.run(
        cmd,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=capture,
        check=check,
        timeout=timeout,
        env=run_env,
    )


def parse_usage(text: str) -> Dict[str, Any]:
    balance_m = re.search(r"Current balance:\s*([0-9.]+)", text)
    rate_m = re.search(r"Usage rate:\s*([0-9.]+)", text)
    active_m = re.search(r"Active assignments:\s*(\d+)", text)
    return {
        "balance_cu": float(balance_m.group(1)) if balance_m else None,
        "rate_cu_per_hr": float(rate_m.group(1)) if rate_m else None,
        "active_assignments": int(active_m.group(1)) if active_m else None,
        "raw": text.strip(),
    }


def parse_sessions(text: str) -> List[str]:
    if "No active sessions" in text:
        return []
    sessions: List[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("[colab]") or s.startswith("Session") or s.startswith("---"):
            continue
        m = re.match(r"^\[([^\]]+)\]", s)
        if m:
            name = m.group(1).strip()
            if name and name != "?":
                sessions.append(name)
            continue
        parts = s.split()
        if parts:
            name = parts[0].strip("[]")
            if name not in {"Name", "SESSION", "ID", "?"} and not name.startswith("─"):
                sessions.append(name)
    return sessions


def get_usage_safe(auth: Optional[str] = None) -> Dict[str, Any]:
    try:
        res = run_colab(["usage"], auth=auth, check=False, timeout=30)
        if res.returncode == 0:
            return parse_usage(res.stdout + "\n" + res.stderr)
        return {"error": (res.stderr or res.stdout).strip()}
    except Exception as exc:
        return {"error": str(exc)}


def get_sessions_safe(auth: Optional[str] = None) -> Tuple[List[str], str]:
    try:
        res = run_colab(["sessions"], auth=auth, check=False, timeout=30)
        raw = (res.stdout + "\n" + res.stderr).strip()
        return parse_sessions(raw), raw
    except Exception as exc:
        return [], str(exc)


def ensure_studio_dirs(studio_dir: Path) -> Path:
    for sub in ["01_voices", "02_avatars", "03_scripts", "04_outputs", "05_tmp_chunks"]:
        (studio_dir / sub).mkdir(parents=True, exist_ok=True)
    ledger = studio_dir / "studio.json"
    if not ledger.exists():
        ledger.write_text(
            json.dumps(
                {
                    "created_at": now_iso(),
                    "default_gpu": DEFAULT_GPU,
                    "jobs": [],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return studio_dir


def record_job(studio_dir: Path, entry: Dict[str, Any]) -> None:
    ledger = studio_dir / "studio.json"
    ensure_studio_dirs(studio_dir)
    try:
        data = json.loads(ledger.read_text(encoding="utf-8"))
    except Exception:
        data = {"created_at": now_iso(), "default_gpu": DEFAULT_GPU, "jobs": []}
    data.setdefault("jobs", []).append(entry)
    ledger.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def stop_session_safe(session: str, auth: Optional[str] = None) -> None:
    print(f"[safety] Stopping Colab session '{session}'...", flush=True)
    res = run_colab(["stop", "-s", session], auth=auth, check=False, timeout=60)
    if res.returncode == 0:
        print(f"[safety] Session '{session}' stopped.", flush=True)
    else:
        msg = (res.stderr or res.stdout).strip()
        print(f"[safety] Stop returned non-zero ({res.returncode}): {msg}", flush=True)


def report_billing(auth: Optional[str] = None) -> Dict[str, Any]:
    usage = get_usage_safe(auth=auth)
    rate = usage.get("rate_cu_per_hr")
    active = usage.get("active_assignments")
    bal = usage.get("balance_cu")
    print(
        f"[billing] Active={active} | Rate={rate}/hr | Remaining={bal} CU",
        flush=True,
    )
    return usage


def print_warm_session_notice(session: str, gpu: str, usage: Dict[str, Any]) -> None:
    rate = usage.get("rate_cu_per_hr")
    bal = usage.get("balance_cu")
    print(
        f"\n[WARM SESSION ACTIVE] Session '{session}' ({gpu}) is KEPT ALIVE "
        f"(Rate={rate}/hr, Remaining={bal} CU) so you can continue iterating without re-queuing.\n"
        f">>> Confirm with user: 产出已完成，还要继续调整吗？不需要继续的话请运行 "
        f"`python3 {Path(__file__)} stop-all` 关机停表。",
        flush=True,
    )


def ensure_warm_gpu_session(
    session: str,
    gpu: str = DEFAULT_GPU,
    auth: Optional[str] = None,
    provision_timeout: int = 180,
    request_timeout: int = 45,
    assign_retries: int = 2,
    retry_backoff: int = 5,
) -> str:
    """Reuse an already-warm session if present; otherwise provision an L4+ GPU (never downgrades to T4).

    Timeout hierarchy (strictly decoupled):
    - `request_timeout` (COLAB_CLI_REQUEST_TIMEOUT, default 45s): per-HTTP-request read timeout.
    - `assign_retries` (COLAB_CLI_ASSIGN_RETRIES, default 2) + `retry_backoff` (5s -> 5s, 10s):
      deterministic worst-case internal retry budget = (retries+1)*request_timeout + backoff_sum.
    - `provision_timeout`: outer guard, automatically padded >= internal budget + 30s so `colab new`
      always completes its own retries and reports Google's true HTTP error (503/400/412) live.
    """
    active_list, _ = get_sessions_safe(auth=auth)
    if session in active_list:
        print(f"[colab] Reusing warm session '{session}'.", flush=True)
        return gpu

    colab_bin = find_colab_bin()
    if not colab_bin:
        raise RuntimeError("colab CLI not found. Install via: uv tool install google-colab-cli")

    backoff_sum = sum(retry_backoff * (2 ** i) for i in range(assign_retries))
    internal_max = (assign_retries + 1) * request_timeout + backoff_sum
    outer_guard = max(provision_timeout, internal_max + 30)

    cmd = [colab_bin]
    if auth:
        cmd.extend(["--auth", auth])
    cmd.extend(["new", "-s", session, "--gpu", gpu])

    run_env = os.environ.copy()
    run_env["PYTHONUNBUFFERED"] = "1"
    run_env["PYTHONUTF8"] = "1"
    run_env["COLAB_CLI_REQUEST_TIMEOUT"] = str(request_timeout)
    run_env["COLAB_CLI_ASSIGN_RETRIES"] = str(assign_retries)
    run_env["COLAB_CLI_RETRY_BACKOFF"] = str(retry_backoff)

    print(
        f"[colab] Provisioning {gpu} session '{session}' "
        f"(per_req={request_timeout}s, retries={assign_retries}, guard={outer_guard}s)...",
        flush=True,
    )

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        env=run_env,
    )
    assert proc.stdout is not None

    timed_out = threading.Event()

    def _kill_on_guard() -> None:
        if proc.poll() is None:
            timed_out.set()
            try:
                proc.kill()
            except Exception:
                pass

    timer = threading.Timer(outer_guard, _kill_on_guard)
    timer.daemon = True
    timer.start()

    output_lines: List[str] = []
    try:
        for line in proc.stdout:
            output_lines.append(line)
            print(line, end="", flush=True)
        rc = proc.wait(timeout=15)
    finally:
        timer.cancel()

    if timed_out.is_set():
        still_active, _ = get_sessions_safe(auth=auth)
        if session in still_active:
            stop_session_safe(session, auth=auth)
        raise TimeoutError(
            f"{gpu} provisioning exceeded outer guard {outer_guard}s "
            f"(likely Google Colab capacity congestion or network stall). "
            "Retry shortly or explicitly switch GPU via `--gpu G4` / `--gpu A100`."
        )

    if rc == 0:
        print(f"[colab] Session '{session}' ({gpu}) is ready and will stay warm.", flush=True)
        return gpu

    tail = "".join(output_lines[-12:]).strip()
    raise RuntimeError(
        f"Failed to provision {gpu} session '{session}' (exit={rc}).\n"
        f"Colab output:\n{tail or '(no output)'}\n"
        "Tip: If Google Colab reports 503/400 capacity congestion on L4, retry shortly or pass `--gpu G4` / `--gpu A100`."
    )


def colab_upload(session: str, local_path: Path, remote_path: str, auth: Optional[str] = None) -> None:
    print(f"[upload] {local_path.name} -> {remote_path}", flush=True)
    res = run_colab(
        ["upload", "-s", session, str(local_path), remote_path],
        auth=auth,
        check=False,
        timeout=300,
    )
    if res.returncode != 0:
        raise RuntimeError(f"Upload failed ({local_path} -> {remote_path}): {res.stderr or res.stdout}")


def colab_download(session: str, remote_path: str, local_path: Path, auth: Optional[str] = None) -> None:
    local_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"[download] {remote_path} -> {local_path}", flush=True)
    res = run_colab(
        ["download", "-s", session, remote_path, str(local_path)],
        auth=auth,
        check=False,
        timeout=600,
    )
    if res.returncode != 0:
        raise RuntimeError(f"Download failed ({remote_path} -> {local_path}): {res.stderr or res.stdout}")


def colab_exec_script(
    session: str,
    script_path: Path,
    env_vars: Dict[str, str],
    auth: Optional[str] = None,
    idle_timeout: int = 300,
    wall_timeout: int = 1800,
) -> None:
    """Run a remote Python script on the warm Colab session with strictly separated timeouts:

    - `idle_timeout` (default 300s): max silence without any stdout/stderr output (passed to
      `colab exec --timeout` AND independently enforced locally via watchdog thread for
      cross-version google-colab-cli + Windows/macOS/Linux compatibility).
    - `wall_timeout` (default 1800s): hard total wall-clock cap for the entire stage, even
      while output is continuously streaming.
    """
    colab_upload(session, script_path, f"/content/{script_path.name}", auth=auth)
    launcher = (
        "import os, subprocess, sys\n"
        "env = os.environ.copy()\n"
        f"env.update({json.dumps(env_vars, ensure_ascii=False)})\n"
        "env['PYTHONUNBUFFERED'] = '1'\n"
        "env['MPLBACKEND'] = 'Agg'\n"
        f"p = subprocess.Popen([sys.executable, '-u', '/content/{script_path.name}'], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)\n"
        "for line in p.stdout:\n"
        "    print(line, end='', flush=True)\n"
        "rc = p.wait()\n"
        "if rc != 0:\n"
        "    raise RuntimeError(f'Remote script failed with exit code {rc}')\n"
    )
    colab_bin = find_colab_bin()
    if not colab_bin:
        raise RuntimeError("colab CLI not found. Install via: uv tool install google-colab-cli")
    cmd = [colab_bin]
    if auth:
        cmd.extend(["--auth", auth])
    cmd.extend(["exec", "-s", session, "--timeout", str(idle_timeout)])

    print(
        f"[exec] Running {script_path.name} on '{session}' "
        f"(idle_timeout={idle_timeout}s, wall_timeout={wall_timeout}s)...",
        flush=True,
    )

    for attempt in (1, 2):
        run_env = os.environ.copy()
        run_env["PYTHONUTF8"] = "1"
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=run_env,
        )
        assert proc.stdin is not None and proc.stdout is not None
        proc.stdin.write(launcher)
        proc.stdin.close()

        conn_lost = False
        remote_failed = False
        start_ts = time.monotonic()
        last_output_ts = [start_ts]
        timeout_reason: List[str] = []
        stop_watch = threading.Event()

        def _watchdog() -> None:
            while not stop_watch.wait(2.0):
                if proc.poll() is not None:
                    return
                now = time.monotonic()
                if idle_timeout > 0 and (now - last_output_ts[0]) > (idle_timeout + 15):
                    timeout_reason.append(
                        f"Idle timeout: {script_path.name} produced no output for >{idle_timeout}s"
                    )
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    return
                if wall_timeout > 0 and (now - start_ts) > wall_timeout:
                    timeout_reason.append(
                        f"Wall-clock timeout: {script_path.name} exceeded total limit of {wall_timeout}s"
                    )
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    return

        watcher = threading.Thread(target=_watchdog, daemon=True)
        watcher.start()

        try:
            ansi_re = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
            for line in proc.stdout:
                last_output_ts[0] = time.monotonic()
                print(line, end="", flush=True)
                plain = ansi_re.sub("", line)
                if "Connection was lost." in plain:
                    conn_lost = True
                    proc.kill()
                    break
                if "Remote script failed with exit code" in plain:
                    remote_failed = True
            rc = proc.wait(timeout=15)
        finally:
            stop_watch.set()
            watcher.join(timeout=3)

        if timeout_reason:
            raise TimeoutError(timeout_reason[0])
        if conn_lost and attempt == 1:
            print("[colab] Transient WebSocket drop detected; retrying exec in 3s...", flush=True)
            time.sleep(3)
            continue
        if conn_lost or remote_failed or rc != 0:
            raise RuntimeError(
                f"Remote script {script_path.name} failed (rc={rc}, conn_lost={conn_lost}, remote_failed={remote_failed})"
            )
        return


# ---------------- Internal Stage Runners (reused by both standalone cmds & pipeline) ---------------- #


def _run_avatar_stage(
    studio_dir: Path,
    image_path: Path,
    prompt: str,
    orientation: str,
    frames: int,
    steps: int,
    guidance_scale: float,
    model_id: str,
    output_name: Optional[str],
    gpu: str,
    session: str,
    auth: Optional[str],
    auto_stop: bool,
) -> Path:
    if not image_path.exists():
        raise FileNotFoundError(f"Portrait image not found: {image_path}")
    out_name = output_name or f"{image_path.stem}_loop"
    job_id = f"avatar_{out_name}_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}"
    out_mp4 = studio_dir / "02_avatars" / f"{out_name}.mp4"

    before = get_usage_safe(auth=auth)
    t0 = time.time()
    try:
        ensure_warm_gpu_session(session, gpu=gpu, auth=auth)
        colab_upload(session, image_path, f"/content/portrait{image_path.suffix.lower()}", auth=auth)
        env_vars = {
            "INPUT_IMAGE": f"/content/portrait{image_path.suffix.lower()}",
            "OUTPUT_MP4": "/content/avatar_loop.mp4",
            "PROMPT": prompt,
            "ORIENTATION": orientation,
            "NUM_FRAMES": str(frames),
            "STEPS": str(steps),
            "GUIDANCE_SCALE": str(guidance_scale),
            "MODEL_ID": model_id,
        }
        colab_exec_script(
            session,
            REMOTE_DIR / "colab_avatar_wan22.py",
            env_vars,
            auth=auth,
            idle_timeout=300,
            wall_timeout=3600,
        )
        download_atomic(session, "/content/avatar_loop.mp4", out_mp4, auth)
    finally:
        if auto_stop:
            stop_session_safe(session, auth=auth)

    after = report_billing(auth=auth)
    elapsed = round(time.time() - t0, 1)
    cu_spent = (
        round(before["balance_cu"] - after["balance_cu"], 3)
        if before.get("balance_cu") is not None and after.get("balance_cu") is not None
        else None
    )
    record_job(
        studio_dir,
        {
            "timestamp": now_iso(),
            "stage": "avatar",
            "job_id": job_id,
            "gpu": gpu,
            "elapsed_sec": elapsed,
            "cu_spent": cu_spent,
            "balance_after": after.get("balance_cu"),
            "output": str(out_mp4),
        },
    )
    print(f"\n[DONE] Looping avatar video saved: {out_mp4} (elapsed={elapsed}s, cu_spent={cu_spent})")
    if not auto_stop:
        print_warm_session_notice(session, gpu, after)
    return out_mp4


def _run_voice_stage(
    studio_dir: Path,
    ref_audio: Path,
    ref_text: str,
    script_path: Optional[Path],
    inline_text: str,
    style: str,
    instruct: Optional[str],
    denoise_ref: bool,
    model_id: str,
    job_id: Optional[str],
    gpu: str,
    session: str,
    auth: Optional[str],
    auto_stop: bool,
) -> Path:
    if not ref_audio.exists():
        raise FileNotFoundError(f"Reference audio not found: {ref_audio}")

    if not ref_text:
        sidecar = ref_audio.with_suffix(".txt")
        if sidecar.exists():
            ref_text = sidecar.read_text(encoding="utf-8").strip()

    if script_path:
        tts_text = script_path.read_text(encoding="utf-8").strip()
        base_name = script_path.stem
    elif inline_text:
        tts_text = inline_text.strip()
        base_name = "voice"
    else:
        raise ValueError("Provide either --script <path> or --text <string>")

    jid = job_id or f"tts_{base_name}_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}"
    out_wav = studio_dir / "04_outputs" / f"{jid}.wav"
    inst = instruct if instruct is not None else STYLE_INSTRUCT_MAP.get(style, "")

    before = get_usage_safe(auth=auth)
    t0 = time.time()
    try:
        ensure_warm_gpu_session(session, gpu=gpu, auth=auth)
        colab_upload(session, ref_audio, f"/content/ref_audio{ref_audio.suffix.lower()}", auth=auth)
        tmp_txt = studio_dir / "05_tmp_chunks" / f"{jid}_text.txt"
        tmp_txt.write_text(tts_text, encoding="utf-8")
        colab_upload(session, tmp_txt, "/content/tts_text.txt", auth=auth)

        env_vars = {
            "REF_AUDIO_PATH": f"/content/ref_audio{ref_audio.suffix.lower()}",
            "REF_TEXT": ref_text or "",
            "TTS_TEXT_FILE": "/content/tts_text.txt",
            "INSTRUCT_TEXT": inst,
            "STYLE_MODE": style,
            "DENOISE_REF": "1" if denoise_ref else "0",
            "OUTPUT_WAV": "/content/tts_output.wav",
            "MODEL_ID": model_id,
        }
        colab_exec_script(
            session,
            REMOTE_DIR / "colab_tts_cosyvoice3.py",
            env_vars,
            auth=auth,
            idle_timeout=300,
            wall_timeout=1800,
        )
        download_atomic(session, "/content/tts_output.wav", out_wav, auth)
    finally:
        if auto_stop:
            stop_session_safe(session, auth=auth)

    after = report_billing(auth=auth)
    elapsed = round(time.time() - t0, 1)
    cu_spent = (
        round(before["balance_cu"] - after["balance_cu"], 3)
        if before.get("balance_cu") is not None and after.get("balance_cu") is not None
        else None
    )
    record_job(
        studio_dir,
        {
            "timestamp": now_iso(),
            "stage": "voice",
            "job_id": jid,
            "gpu": gpu,
            "style": style,
            "elapsed_sec": elapsed,
            "cu_spent": cu_spent,
            "balance_after": after.get("balance_cu"),
            "output": str(out_wav),
        },
    )
    print(f"\n[DONE] Voice saved: {out_wav} (elapsed={elapsed}s, cu_spent={cu_spent})")
    if not auto_stop:
        print_warm_session_notice(session, gpu, after)
    return out_wav


def _run_video_stage(
    studio_dir: Path,
    avatar_path: Path,
    audio_path: Path,
    chunk_seconds: int,
    bbox_shift: int,
    subtitles: bool,
    subtitle_lang: str,
    job_id: Optional[str],
    gpu: str,
    session: str,
    auth: Optional[str],
    auto_stop: bool,
) -> Path:
    if not avatar_path.exists():
        raise FileNotFoundError(f"Avatar video not found: {avatar_path}")
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    jid = job_id or f"vid_{avatar_path.stem}_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}"
    if job_id:
        local_id(job_id)
    if chunk_seconds < 1:
        raise ValueError("Chunk length must be positive.")
    cache_key = chunk_fingerprint(avatar_path, audio_path, chunk_seconds, bbox_shift)
    chunk_dir = studio_dir / "05_tmp_chunks" / jid
    chunk_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = studio_dir / "04_outputs" / f"{jid}_final.mp4"

    before = get_usage_safe(auth=auth)
    t0 = time.time()
    total_chunks = 0
    try:
        ensure_warm_gpu_session(session, gpu=gpu, auth=auth)
        colab_upload(session, avatar_path, "/content/av_avatar.mp4", auth=auth)
        colab_upload(session, audio_path, f"/content/av_audio{audio_path.suffix.lower()}", auth=auth)

        prep_env = {
            "MODE": "prepare",
            "AVATAR_VIDEO": "/content/av_avatar.mp4",
            "AUDIO_FILE": f"/content/av_audio{audio_path.suffix.lower()}",
            "CHUNK_SECONDS": str(chunk_seconds),
            "WORK_DIR": "/content/av_job",
        }
        colab_exec_script(
            session,
            REMOTE_DIR / "colab_lipsync_musetalk.py",
            prep_env,
            auth=auth,
            idle_timeout=300,
            wall_timeout=1800,
        )

        manifest_local = chunk_dir / "manifest.json"
        download_atomic(session, "/content/av_job/manifest.json", manifest_local, auth)
        manifest = json.loads(manifest_local.read_text(encoding="utf-8"))
        total_chunks = int(manifest["total_chunks"])
        print(
            f"[plan] Audio duration={manifest.get('audio_duration_sec')}s -> {total_chunks} chunk(s) of <={chunk_seconds}s",
            flush=True,
        )

        if total_chunks < 1:
            raise ValueError("Empty chunk manifest.")
        cache_path = chunk_dir / "chunks-v1.json"
        previous = read_checkpoint(cache_path)
        cache = previous.get("chunks") if previous.get("key") == cache_key else {}
        if not isinstance(cache, dict):
            cache = {}
        for idx in range(total_chunks):
            local_chunk = chunk_dir / f"chunk_{idx:03d}.mp4"
            remote_chunk = f"/content/av_job/rendered/chunk_{idx:03d}.mp4"
            source = fingerprint(cache_key, idx, total_chunks)
            if matches_cache(cache.get(str(idx), {}), source, local_chunk):
                print(
                    f"[resume] Chunk {idx + 1}/{total_chunks} already cached locally; uploading for merge.",
                    flush=True,
                )
                colab_upload(session, local_chunk, remote_chunk, auth=auth)
                continue

            print(f"[progress] Rendering chunk {idx + 1}/{total_chunks} on Colab {gpu}...", flush=True)
            render_env = {
                "MODE": "render_chunk",
                "CHUNK_INDEX": str(idx),
                "WORK_DIR": "/content/av_job",
                "BBOX_SHIFT": str(bbox_shift),
            }
            colab_exec_script(
                session,
                REMOTE_DIR / "colab_lipsync_musetalk.py",
                render_env,
                auth=auth,
                idle_timeout=300,
                wall_timeout=1800,
            )
            digest = download_atomic(session, remote_chunk, local_chunk, auth)
            cache[str(idx)] = {"input": source, "output": digest}
            save_checkpoint(cache_path, {"key": cache_key, "chunks": cache})
            print(f"[progress] Chunk {idx + 1}/{total_chunks} saved locally -> {local_chunk.name}", flush=True)

        merge_env = {
            "MODE": "merge",
            "WORK_DIR": "/content/av_job",
            "OUTPUT_MP4": "/content/av_final.mp4",
            "BURN_SUBTITLES": "1" if subtitles else "0",
            "SUBTITLE_LANG": subtitle_lang,
        }
        colab_exec_script(
            session,
            REMOTE_DIR / "colab_lipsync_musetalk.py",
            merge_env,
            auth=auth,
            idle_timeout=300,
            wall_timeout=1200,
        )
        download_atomic(session, "/content/av_final.mp4", out_mp4, auth)
    finally:
        if auto_stop:
            stop_session_safe(session, auth=auth)

    after = report_billing(auth=auth)
    elapsed = round(time.time() - t0, 1)
    cu_spent = (
        round(before["balance_cu"] - after["balance_cu"], 3)
        if before.get("balance_cu") is not None and after.get("balance_cu") is not None
        else None
    )
    record_job(
        studio_dir,
        {
            "timestamp": now_iso(),
            "stage": "video",
            "job_id": jid,
            "gpu": gpu,
            "chunks": total_chunks,
            "subtitles": bool(subtitles),
            "elapsed_sec": elapsed,
            "cu_spent": cu_spent,
            "balance_after": after.get("balance_cu"),
            "output": str(out_mp4),
        },
    )
    print(f"\n[DONE] Final video saved: {out_mp4} (elapsed={elapsed}s, cu_spent={cu_spent})")
    if not auto_stop:
        print_warm_session_notice(session, gpu, after)
    return out_mp4


# ---------------- CLI Subcommands ---------------- #


def cmd_init(args: argparse.Namespace) -> int:
    studio_dir = ensure_studio_dirs(Path(args.studio_dir).expanduser().resolve())
    print(f"Initialized studio directory: {studio_dir}")
    for sub in ["01_voices", "02_avatars", "03_scripts", "04_outputs", "05_tmp_chunks"]:
        print(f"  - {studio_dir / sub}")
    return 0


def cmd_bootstrap(args: argparse.Namespace) -> int:
    """Stage 0 cross-platform pre-flight check & installer (macOS / Windows / Linux)."""
    studio_dir = ensure_studio_dirs(Path(args.studio_dir).expanduser().resolve())
    print(f"=== Stage 0 Cross-Platform Pre-flight Check ({sys.platform}, Python {sys.version.split()[0]}) ===")

    if sys.version_info < (3, 10):
        print(f"[WARN] Python 3.10+ recommended; current is {sys.version.split()[0]}")
    else:
        print(f"[OK] Python {sys.version.split()[0]}")

    uv_bin = shutil.which("uv")
    print(f"[INFO] uv: {uv_bin or 'not installed (will use pip if needed)'}")

    colab_bin = find_colab_bin()
    if not colab_bin:
        print("[MISSING] google-colab-cli (`colab`) is not installed.")
        if args.install:
            if uv_bin:
                print("[INSTALL] Running: uv tool install google-colab-cli ...", flush=True)
                subprocess.run([uv_bin, "tool", "install", "google-colab-cli"], check=True)
            else:
                print(f"[INSTALL] Running: {sys.executable} -m pip install --user google-colab-cli ...", flush=True)
                subprocess.run([sys.executable, "-m", "pip", "install", "--user", "google-colab-cli"], check=True)
            colab_bin = find_colab_bin()
            if not colab_bin:
                print(
                    "[WARN] Installed google-colab-cli, but `colab` is not yet on PATH.\n"
                    "  - macOS/Linux: add `$HOME/.local/bin` to PATH\n"
                    "  - Windows: add `%USERPROFILE%\\.local\\bin` or `%APPDATA%\\Python\\Python3xx\\Scripts` to PATH"
                )
                return 1
            print(f"[OK] Installed colab CLI: {colab_bin}")
        else:
            print("  -> Run `studio.py bootstrap --install` to auto-install cross-platform.")
            return 1
    else:
        print(f"[OK] colab CLI: {colab_bin}")

    who = run_colab(["whoami"], auth=args.auth, check=False, timeout=25)
    if who.returncode != 0:
        print("[MISSING] Google Colab is not signed in.")
        print("  -> Run `colab --auth=oauth2 sessions` and complete Google sign-in in your browser.")
        return 1
    email_m = re.search(r"Email:\s*(\S+)", who.stdout)
    print(f"[OK] Google Auth: {email_m.group(1) if email_m else 'authenticated'}")

    usage = get_usage_safe(auth=args.auth)
    bal = usage.get("balance_cu")
    rate = usage.get("rate_cu_per_hr")
    active = usage.get("active_assignments")
    print(f"[INFO] Colab Usage: balance={bal} CU | rate={rate}/hr | active={active}")
    if bal is None or bal <= 0:
        print("[MISSING] No Compute Units available for L4+. Run `colab pay` to top up or subscribe to Colab Pro.")
        return 1

    print(f"[OK] Local Studio Dir: {studio_dir}")
    print("\n=== ALL PRE-FLIGHT CHECKS PASSED (READY FOR L4+) ===")
    return 0


def cmd_open_recorder(args: argparse.Namespace) -> int:
    """Open the OS native Voice Recorder first (macOS Voice Memos / Windows Sound Recorder / Linux), plus 01_voices folder."""
    studio_dir = ensure_studio_dirs(Path(args.studio_dir).expanduser().resolve())
    voices_dir = studio_dir / "01_voices"

    if sys.platform == "darwin":
        print(f"[recorder] Opening macOS native Voice Memos + folder: {voices_dir}", flush=True)
        res = subprocess.run(["open", "-b", "com.apple.VoiceMemos"], check=False)
        if res.returncode != 0:
            subprocess.run(["open", "/System/Applications/VoiceMemos.app"], check=False)
        subprocess.run(["open", str(voices_dir)], check=False)
        print("Tip: Record 10-15s in Voice Memos, preview it, then drag/drop the clip directly into the opened 01_voices folder.")
        return 0

    if os.name == "nt":
        print(f"[recorder] Opening Windows native Sound Recorder + folder: {voices_dir}", flush=True)
        subprocess.run(["cmd", "/c", "start", "", "ms-callrecording:"], check=False)
        subprocess.run(["explorer", str(voices_dir)], check=False)
        print("Tip: Record 10-15s in Windows Sound Recorder, then copy/drag the saved .m4a into the opened 01_voices folder.")
        return 0

    # Linux: try native GUI recorders first, otherwise fall back to browser record-ui
    for app in ("gnome-sound-recorder", "audio-recorder"):
        if shutil.which(app):
            print(f"[recorder] Opening native Linux recorder: {app}", flush=True)
            subprocess.Popen([app])
            if shutil.which("xdg-open"):
                subprocess.Popen(["xdg-open", str(voices_dir)])
            return 0

    print("[recorder] No native desktop voice recorder found; falling back to cross-platform browser recorder (record-ui).")
    return cmd_record_ui(args)


def cmd_doctor(args: argparse.Namespace) -> int:
    studio_dir = Path(args.studio_dir).expanduser().resolve()
    if args.init:
        ensure_studio_dirs(studio_dir)

    report: Dict[str, Any] = {
        "checked_at": now_iso(),
        "colab_bin": find_colab_bin(),
        "auth": {},
        "usage": {},
        "active_sessions": [],
        "studio_dir": str(studio_dir),
        "studio_exists": studio_dir.exists(),
        "ready": False,
        "next_actions": [],
    }

    if not report["colab_bin"]:
        report["next_actions"].append(
            "Install google-colab-cli: uv tool install google-colab-cli (or pip install google-colab-cli)"
        )
    else:
        who = run_colab(["whoami"], auth=args.auth, check=False, timeout=25)
        if who.returncode == 0:
            email_m = re.search(r"Email:\s*(\S+)", who.stdout)
            prov_m = re.search(r"Auth provider:\s*(\S+)", who.stdout)
            exp_m = re.search(r"Expires in:\s*(.+)", who.stdout)
            report["auth"] = {
                "authenticated": True,
                "email": email_m.group(1) if email_m else None,
                "provider": prov_m.group(1) if prov_m else None,
                "expires_in": exp_m.group(1).strip() if exp_m else None,
            }
        else:
            report["auth"] = {"authenticated": False, "error": (who.stderr or who.stdout).strip()}
            report["next_actions"].append("Sign in to Google Colab in browser: colab --auth=oauth2 sessions")

        if report["auth"].get("authenticated"):
            usage = get_usage_safe(auth=args.auth)
            report["usage"] = usage
            sessions, _ = get_sessions_safe(auth=args.auth)
            report["active_sessions"] = sessions
            bal = usage.get("balance_cu")
            if bal is not None and bal < 2.0:
                report["next_actions"].append(
                    "Low Colab Compute Units (<2 CU). Run `colab pay` to top up Pay-As-You-Go or Colab Pro."
                )
            if sessions:
                report["next_actions"].append(
                    f"Warm Colab session(s) currently active ({', '.join(sessions)}). Reuse them or run `studio.py stop-all` when done."
                )

    if not studio_dir.exists():
        report["next_actions"].append(f"Initialize studio directory: studio.py init --studio-dir {studio_dir}")

    report["ready"] = bool(
        report["colab_bin"]
        and report["auth"].get("authenticated")
        and (report["usage"].get("balance_cu") or 0) > 0
        and studio_dir.exists()
    )

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    print("=== Colab Avatar Studio Doctor (L4+ Warm Session Edition) ===")
    print(f"colab CLI:       {report['colab_bin'] or 'MISSING'}")
    if report["auth"].get("authenticated"):
        print(
            f"Google Auth:     OK ({report['auth'].get('email')}, provider={report['auth'].get('provider')}, expires={report['auth'].get('expires_in')})"
        )
    else:
        print(f"Google Auth:     NOT SIGNED IN ({report['auth'].get('error', '')})")
    u = report["usage"]
    if u and not u.get("error"):
        print(
            f"Compute Units:   {u.get('balance_cu')} CU | Rate: {u.get('rate_cu_per_hr')}/hr | Active: {u.get('active_assignments')}"
        )
    print(f"Active Sessions: {report['active_sessions'] or 'None (0 burning)'}")
    print(f"Studio Dir:      {studio_dir} ({'OK' if studio_dir.exists() else 'NOT INITIALIZED'})")
    print(f"Overall Ready:   {'YES' if report['ready'] else 'NEEDS ACTION'}")
    if report["next_actions"]:
        print("\nNext Actions:")
        for idx, act in enumerate(report["next_actions"], 1):
            print(f"  {idx}. {act}")
    return 0


def cmd_inventory(args: argparse.Namespace) -> int:
    studio_dir = Path(args.studio_dir).expanduser().resolve()
    ensure_studio_dirs(studio_dir)

    voices = []
    for f in sorted((studio_dir / "01_voices").iterdir()):
        if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
            txt = f.with_suffix(".txt")
            voices.append({
                "name": f.stem,
                "path": str(f),
                "size_kb": round(f.stat().st_size / 1024, 1),
                "has_transcript": txt.exists(),
                "transcript_path": str(txt) if txt.exists() else None,
            })

    avatar_photos, avatar_videos = [], []
    for f in sorted((studio_dir / "02_avatars").iterdir()):
        if not f.is_file():
            continue
        ext = f.suffix.lower()
        if ext in IMAGE_EXTS:
            avatar_photos.append({"name": f.stem, "path": str(f), "size_kb": round(f.stat().st_size / 1024, 1)})
        elif ext in VIDEO_EXTS:
            avatar_videos.append({"name": f.stem, "path": str(f), "size_mb": round(f.stat().st_size / (1024 * 1024), 2)})

    scripts = []
    for f in sorted((studio_dir / "03_scripts").iterdir()):
        if f.is_file() and f.suffix.lower() in SCRIPT_EXTS:
            text = f.read_text(encoding="utf-8", errors="ignore").strip()
            scripts.append({"name": f.name, "path": str(f), "chars": len(text)})

    outputs = []
    for f in sorted((studio_dir / "04_outputs").iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if f.is_file() and f.suffix.lower() in (AUDIO_EXTS | VIDEO_EXTS):
            outputs.append({"name": f.name, "path": str(f), "size_mb": round(f.stat().st_size / (1024 * 1024), 2)})

    inv = {
        "studio_dir": str(studio_dir),
        "voices": voices,
        "avatar_photos": avatar_photos,
        "avatar_videos": avatar_videos,
        "scripts": scripts,
        "outputs": outputs[:20],
    }
    if args.json:
        print(json.dumps(inv, ensure_ascii=False, indent=2))
        return 0

    print(f"=== Local Asset Inventory ({studio_dir}) ===")
    print(f"\n[01_voices] Reference Voices ({len(voices)}):")
    for v in voices or [{"name": "(empty — run record-voice or drop a 10-15s clip)", "has_transcript": None}]:
        if v.get("has_transcript") is None:
            print(f"  - {v['name']}")
        else:
            tr = "with .txt" if v["has_transcript"] else "NO .txt (recommended)"
            print(f"  - {v['name']} ({v['size_kb']} KB, {tr}) -> {v['path']}")

    print(f"\n[02_avatars] Portrait Photos ({len(avatar_photos)}) & Loop Videos ({len(avatar_videos)}):")
    for p in avatar_photos:
        print(f"  - [photo] {p['name']} ({p['size_kb']} KB) -> {p['path']}")
    for v in avatar_videos:
        print(f"  - [video] {v['name']} ({v['size_mb']} MB) -> {v['path']}")
    if not avatar_photos and not avatar_videos:
        print("  - (empty — add a clear portrait photo or 10-60s talking video)")

    print(f"\n[03_scripts] Scripts ({len(scripts)}):")
    for s in scripts:
        print(f"  - {s['name']} ({s['chars']} chars) -> {s['path']}")

    print(f"\n[04_outputs] Recent Outputs ({len(outputs)} total):")
    for o in outputs[:10]:
        print(f"  - {o['name']} ({o['size_mb']} MB) -> {o['path']}")
    return 0


def cmd_start(args: argparse.Namespace) -> int:
    ensure_warm_gpu_session(args.session, gpu=args.gpu, auth=args.auth, provision_timeout=args.timeout)
    usage = report_billing(auth=args.auth)
    print_warm_session_notice(args.session, args.gpu, usage)
    return 0


def cmd_stop_all(args: argparse.Namespace) -> int:
    sessions, _ = get_sessions_safe(auth=args.auth)
    if not sessions:
        print("[safety] No active sessions found.")
        report_billing(auth=args.auth)
        return 0
    for s in sessions:
        stop_session_safe(s, auth=args.auth)
    time.sleep(2)
    report_billing(auth=args.auth)
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    sessions, _ = get_sessions_safe(auth=args.auth)
    report_billing(auth=args.auth)
    print(f"[sessions] {sessions or 'None'}")
    studio_dir = Path(args.studio_dir).expanduser().resolve()
    ledger = studio_dir / "studio.json"
    if ledger.exists():
        data = json.loads(ledger.read_text(encoding="utf-8"))
        jobs = data.get("jobs", [])[-6:]
        if jobs:
            print("\nRecent Studio Jobs:")
            for j in jobs:
                print(
                    f"  - {j.get('timestamp')} | {j.get('stage')} | {j.get('job_id')} | "
                    f"gpu={j.get('gpu')} | cu_spent={j.get('cu_spent')} | out={j.get('output')}"
                )
    return 0


RECORD_UI_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Colab Avatar Studio · 原声采录器</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
    background: #0F172A; color: #F8FAFC; min-height: 100vh;
    display: flex; align-items: center; justify-content: center; padding: 24px;
  }
  .box {
    width: 100%; max-width: 560px; background: #1E293B;
    border: 1px solid #334155; border-radius: 18px; padding: 28px;
    box-shadow: 0 20px 50px rgba(0,0,0,0.4);
  }
  h1 { font-size: 20px; margin-bottom: 6px; }
  .sub { font-size: 13px; color: #94A3B8; margin-bottom: 18px; }
  .prompt-card {
    background: #0F172A; border: 1px solid #334155; border-radius: 12px;
    padding: 14px 16px; margin-bottom: 18px;
  }
  .prompt-label { font-size: 12px; color: #94A3B8; margin-bottom: 6px; }
  textarea {
    width: 100%; background: transparent; border: none; color: #E2E8F0;
    font-size: 15px; line-height: 1.6; resize: vertical; outline: none; min-height: 76px;
    font-family: inherit;
  }
  .status-bar {
    display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 10px; font-size: 14px;
  }
  .badge {
    display: inline-flex; align-items: center; gap: 8px; font-weight: 600;
  }
  .dot {
    width: 10px; height: 10px; border-radius: 50%; background: #64748B;
  }
  .dot.rec { background: #EF4444; box-shadow: 0 0 12px #EF4444; animation: pulse 1s infinite; }
  .dot.ok  { background: #10B981; }
  @keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: 0.35; } }
  .timer { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 22px; font-weight: 700; }
  canvas {
    width: 100%; height: 84px; background: #0F172A; border-radius: 12px;
    border: 1px solid #334155; margin-bottom: 18px; display: block;
  }
  .controls { display: flex; gap: 10px; flex-wrap: wrap; }
  button {
    flex: 1; min-width: 120px; padding: 12px 16px; border-radius: 10px; border: none;
    font-size: 14px; font-weight: 600; cursor: pointer; transition: opacity 0.15s;
  }
  button:disabled { opacity: 0.4; cursor: not-allowed; }
  .btn-rec  { background: #EF4444; color: #FFF; }
  .btn-stop { background: #F59E0B; color: #111827; }
  .btn-save { background: #10B981; color: #052E16; }
  .btn-sub  { background: #334155; color: #F8FAFC; }
  audio { width: 100%; margin-top: 16px; display: none; }
  .msg { margin-top: 14px; font-size: 13px; color: #94A3B8; min-height: 20px; }
  .msg.done { color: #34D399; font-weight: 600; }
  .msg.err  { color: #F87171; }
</style>
</head>
<body>
<div class="box">
  <h1>原声采录器（建议 10–15 秒）</h1>
  <div class="sub">房间安静、离麦 20–30cm、自然聊天语气。录完可直接试听，满意再保存（将存至 <code>__OUT_PATH__</code>）。</div>

  <div class="prompt-card">
    <div class="prompt-label">麦克风设备（如系统装了 BlackHole 等虚拟声卡，务必选真实物理麦克风）：</div>
    <select id="micSelect" style="width:100%;padding:8px 10px;border-radius:8px;background:#1E293B;color:#F8FAFC;border:1px solid #475569;font-size:13px;margin-bottom:10px;">
      <option value="">正在加载麦克风列表...</option>
    </select>
    <div class="prompt-label">参考台词（可直接修改为你实际念的话，保存时会同步写入同名 .txt 提升克隆相似度）：</div>
    <textarea id="transcript">__DEFAULT_TEXT__</textarea>
  </div>

  <div class="status-bar">
    <span class="badge"><span id="dot" class="dot"></span><span id="stateText">待命：点击下方按钮开始录音</span></span>
    <span id="timer" class="timer">00:00</span>
  </div>

  <canvas id="wave" width="504" height="84"></canvas>

  <div class="controls">
    <button id="btnStart" class="btn-rec">● 开始录音</button>
    <button id="btnStop" class="btn-stop" disabled>■ 停止录音</button>
    <button id="btnSave" class="btn-save" disabled>✓ 确认保存</button>
  </div>

  <audio id="player" controls></audio>
  <div id="msg" class="msg"></div>
</div>

<script>
let audioCtx, stream, source, processor, analyser, rafId, timerId;
let chunks = [];
let sampleRate = 24000;
let startTime = 0;
let wavBlob = null;

const dot = document.getElementById('dot');
const stateText = document.getElementById('stateText');
const timerEl = document.getElementById('timer');
const canvas = document.getElementById('wave');
const ctx = canvas.getContext('2d');
const btnStart = document.getElementById('btnStart');
const btnStop = document.getElementById('btnStop');
const btnSave = document.getElementById('btnSave');
const player = document.getElementById('player');
const msgEl = document.getElementById('msg');
const micSelect = document.getElementById('micSelect');

async function loadMics() {
  try {
    // Request brief permission so device labels are visible
    const tmp = await navigator.mediaDevices.getUserMedia({ audio: true });
    tmp.getTracks().forEach(t => t.stop());
    const devices = await navigator.mediaDevices.enumerateDevices();
    const inputs = devices.filter(d => d.kind === 'audioinput');
    micSelect.innerHTML = '';
    let bestIdx = 0;
    inputs.forEach((d, i) => {
      const opt = document.createElement('option');
      opt.value = d.deviceId;
      opt.textContent = d.label || ('麦克风 ' + (i + 1));
      micSelect.appendChild(opt);
      const low = (d.label || '').toLowerCase();
      if ((low.includes('macbook') || low.includes('built-in') || low.includes('microphone') || low.includes('麦克风')) && !low.includes('blackhole') && !low.includes('virtual') && !low.includes('oray')) {
        bestIdx = i;
      }
    });
    if (inputs.length > 0) micSelect.selectedIndex = bestIdx;
  } catch (e) {
    micSelect.innerHTML = '<option value="">默认麦克风（点击开始录音时将请求权限）</option>';
  }
}
loadMics();

function drawIdle() {
  ctx.fillStyle = '#0F172A';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.strokeStyle = '#334155';
  ctx.beginPath(); ctx.moveTo(0, canvas.height / 2); ctx.lineTo(canvas.width, canvas.height / 2); ctx.stroke();
}
drawIdle();

function drawWave() {
  if (!analyser) return;
  const data = new Uint8Array(analyser.fftSize);
  analyser.getByteTimeDomainData(data);
  ctx.fillStyle = '#0F172A';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.lineWidth = 2.2;
  ctx.strokeStyle = '#38BDF8';
  ctx.beginPath();
  const slice = canvas.width / data.length;
  for (let i = 0; i < data.length; i++) {
    const v = data[i] / 128.0;
    const y = (v * canvas.height) / 2;
    if (i === 0) ctx.moveTo(0, y); else ctx.lineTo(i * slice, y);
  }
  ctx.stroke();
  rafId = requestAnimationFrame(drawWave);
}

function encodeWAV(samples, sr) {
  const buf = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buf);
  const writeStr = (o, s) => { for (let i = 0; i < s.length; i++) view.setUint8(o + i, s.charCodeAt(i)); };
  writeStr(0, 'RIFF');
  view.setUint32(4, 36 + samples.length * 2, true);
  writeStr(8, 'WAVE');
  writeStr(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sr, true);
  view.setUint32(28, sr * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, 'data');
  view.setUint32(40, samples.length * 2, true);
  let offset = 44;
  for (let i = 0; i < samples.length; i++, offset += 2) {
    let s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
  }
  return new Blob([view], { type: 'audio/wav' });
}

function downsample(buffer, inRate, outRate) {
  if (outRate === inRate) return buffer;
  const ratio = inRate / outRate;
  const newLen = Math.round(buffer.length / ratio);
  const result = new Float32Array(newLen);
  for (let i = 0; i < newLen; i++) {
    const start = Math.round(i * ratio);
    const end = Math.min(Math.round((i + 1) * ratio), buffer.length);
    let sum = 0, count = 0;
    for (let j = start; j < end; j++) { sum += buffer[j]; count++; }
    result[i] = count ? sum / count : 0;
  }
  return result;
}

btnStart.onclick = async () => {
  try {
    msgEl.textContent = ''; msgEl.className = 'msg';
    player.style.display = 'none'; wavBlob = null; chunks = [];
    const selectedId = micSelect.value;
    const audioConstraint = selectedId
      ? { deviceId: { exact: selectedId }, echoCancellation: false, noiseSuppression: false, autoGainControl: true }
      : { echoCancellation: false, noiseSuppression: false, autoGainControl: true };
    stream = await navigator.mediaDevices.getUserMedia({ audio: audioConstraint });
    audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    if (audioCtx.state === 'suspended') await audioCtx.resume();
    source = audioCtx.createMediaStreamSource(stream);
    analyser = audioCtx.createAnalyser(); analyser.fftSize = 1024;
    processor = audioCtx.createScriptProcessor(4096, 1, 1);
    processor.onaudioprocess = (e) => { chunks.push(new Float32Array(e.inputBuffer.getChannelData(0))); };
    source.connect(analyser);
    analyser.connect(processor);
    processor.connect(audioCtx.destination);

    startTime = Date.now();
    dot.className = 'dot rec';
    stateText.textContent = '正在录音中... 请自然讲话';
    btnStart.disabled = true; btnStop.disabled = false; btnSave.disabled = true;
    drawWave();
    timerId = setInterval(() => {
      const sec = Math.floor((Date.now() - startTime) / 1000);
      timerEl.textContent = String(Math.floor(sec / 60)).padStart(2, '0') + ':' + String(sec % 60).padStart(2, '0');
    }, 200);
  } catch (e) {
    msgEl.className = 'msg err';
    msgEl.textContent = '无法打开麦克风：' + e.message + '（请在浏览器地址栏允许麦克风权限）';
  }
};

btnStop.onclick = () => {
  clearInterval(timerId); cancelAnimationFrame(rafId);
  if (processor) processor.disconnect();
  if (analyser) analyser.disconnect();
  if (source) source.disconnect();
  if (stream) stream.getTracks().forEach(t => t.stop());
  const inRate = audioCtx ? audioCtx.sampleRate : 48000;
  if (audioCtx) audioCtx.close();

  const totalLen = chunks.reduce((a, b) => a + b.length, 0);
  const merged = new Float32Array(totalLen);
  let off = 0;
  for (const c of chunks) { merged.set(c, off); off += c.length; }
  const ds = downsample(merged, inRate, sampleRate);
  wavBlob = encodeWAV(ds, sampleRate);

  player.src = URL.createObjectURL(wavBlob);
  player.style.display = 'block';
  dot.className = 'dot ok';
  const dur = (ds.length / sampleRate).toFixed(1);
  stateText.textContent = `录制完成（${dur} 秒）— 请先试听，满意再点保存`;
  btnStart.textContent = '↻ 重新录制';
  btnStart.disabled = false; btnStop.disabled = true; btnSave.disabled = false;
  drawIdle();
};

btnSave.onclick = async () => {
  if (!wavBlob) return;
  btnSave.disabled = true;
  msgEl.className = 'msg';
  msgEl.textContent = '正在保存到本地资产库...';
  try {
    const transcript = document.getElementById('transcript').value.trim();
    const res = await fetch('/save?transcript=' + encodeURIComponent(transcript), {
      method: 'POST',
      headers: { 'Content-Type': 'audio/wav' },
      body: wavBlob,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'save failed');
    msgEl.className = 'msg done';
    msgEl.textContent = '✓ 已保存到 ' + data.wav + '！现在可以关闭此页面回到对话继续下一步。';
    btnStart.disabled = true; btnStop.disabled = true;
  } catch (e) {
    msgEl.className = 'msg err';
    msgEl.textContent = '保存失败：' + e.message;
    btnSave.disabled = false;
  }
};
</script>
</body>
</html>
"""


def cmd_record_ui(args: argparse.Namespace) -> int:
    """Cross-platform browser voice recorder (macOS/Windows/Linux, pure Python stdlib)."""
    studio_dir = ensure_studio_dirs(Path(args.studio_dir).expanduser().resolve())
    out_wav = studio_dir / "01_voices" / f"{args.name}.wav"
    out_txt = studio_dir / "01_voices" / f"{args.name}.txt"
    default_text = args.transcript or (
        "大家好，这是一段原声采样测试。今天天气不错，房间也很安静，希望一会儿克隆出来的声音既清晰又自然。"
    )
    html_bytes = (
        RECORD_UI_HTML.replace("__OUT_PATH__", str(out_wav))
        .replace("__DEFAULT_TEXT__", default_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
        .encode("utf-8")
    )

    saved_event = threading.Event()
    saved_info: Dict[str, str] = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *a):
            pass

        def do_GET(self):
            if self.path == "/" or self.path.startswith("/?"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.end_headers()
                self.wfile.write(html_bytes)
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/save":
                self.send_response(404)
                self.end_headers()
                return
            qs = urllib.parse.parse_qs(parsed.query)
            transcript = (qs.get("transcript", [""])[0] or "").strip()
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length)
            out_wav.write_bytes(body)
            if transcript:
                out_txt.write_text(transcript + "\n", encoding="utf-8")
            saved_info["wav"] = str(out_wav)
            saved_info["txt"] = str(out_txt) if transcript else ""
            payload = json.dumps({"ok": True, "wav": str(out_wav), "txt": saved_info["txt"]}, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            saved_event.set()

    server = HTTPServer(("127.0.0.1", args.port), Handler)
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    print(f"[recorder] Local voice recorder ready: {url}", flush=True)
    if not args.no_open:
        webbrowser.open(url)

    server.timeout = 1.0
    deadline = time.time() + args.timeout
    try:
        while not saved_event.is_set() and time.time() < deadline:
            server.handle_request()
    finally:
        server.server_close()

    if not saved_event.is_set():
        raise TimeoutError(f"Recorder closed after {args.timeout}s without saving.")

    print(f"[recorder] Saved WAV: {saved_info['wav']}", flush=True)
    if saved_info.get("txt"):
        print(f"[recorder] Saved TXT: {saved_info['txt']}", flush=True)
    return 0


def cmd_list_mics(args: argparse.Namespace) -> int:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg not found in PATH. Install via `brew install ffmpeg` (macOS) or system package manager.")
    if sys.platform == "darwin":
        res = subprocess.run([ffmpeg_bin, "-f", "avfoundation", "-list_devices", "true", "-i", ""], capture_output=True, text=True)
        print(res.stderr)
    else:
        print("Non-macOS detected. Pass a pre-recorded 10-15s .wav/.m4a/.mp3 into 01_voices/ or record via OS audio tools.")
    return 0


def cmd_record_voice(args: argparse.Namespace) -> int:
    studio_dir = ensure_studio_dirs(Path(args.studio_dir).expanduser().resolve())
    if sys.platform != "darwin":
        raise RuntimeError(
            "Built-in `record-voice` uses macOS AVFoundation. On Windows/Linux, please record a 10-15s "
            "clean voice clip using your OS Voice Recorder or phone and place it (plus matching .txt) into: "
            f"{studio_dir / '01_voices'}"
        )
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg not found in PATH. Install via: brew install ffmpeg")

    out_wav = studio_dir / "01_voices" / f"{args.name}.wav"
    out_txt = studio_dir / "01_voices" / f"{args.name}.txt"
    ping = Path("/System/Library/Sounds/Ping.aiff")
    glass = Path("/System/Library/Sounds/Glass.aiff")
    afplay = shutil.which("afplay")

    print(f"[mic] Recording {args.duration}s from macOS audio device :{args.device} -> {out_wav}", flush=True)
    if afplay and ping.exists():
        subprocess.run([afplay, str(ping)], check=False)

    res = subprocess.run(
        [
            ffmpeg_bin, "-y", "-f", "avfoundation", "-i", f":{args.device}",
            "-t", str(args.duration), "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le",
            str(out_wav),
        ],
        capture_output=True,
        text=True,
    )
    if afplay and glass.exists():
        subprocess.run([afplay, str(glass)], check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Microphone recording failed:\n{res.stderr.strip()}")

    vol = subprocess.run(
        [ffmpeg_bin, "-i", str(out_wav), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    mean_m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", vol.stderr)
    max_m = re.search(r"max_volume:\s*([-\d.]+)\s*dB", vol.stderr)
    mean_db = float(mean_m.group(1)) if mean_m else None
    max_db = float(max_m.group(1)) if max_m else None
    print(f"[mic] Saved: {out_wav} (mean={mean_db} dB, peak={max_db} dB)", flush=True)
    if max_db is not None and max_db <= -60.0:
        print("[WARNING] Audio looks nearly silent! Check macOS Microphone permission.", flush=True)

    if args.transcript:
        out_txt.write_text(args.transcript.strip() + "\n", encoding="utf-8")
        print(f"[mic] Saved transcript: {out_txt}", flush=True)
    return 0


def cmd_avatar(args: argparse.Namespace) -> int:
    studio_dir = ensure_studio_dirs(Path(args.studio_dir).expanduser().resolve())
    final_prompt = args.prompt or MOTION_PRESETS[args.motion_preset]
    _run_avatar_stage(
        studio_dir=studio_dir,
        image_path=Path(args.image).expanduser().resolve(),
        prompt=final_prompt,
        orientation=args.orientation,
        frames=args.frames,
        steps=args.steps,
        guidance_scale=args.guidance_scale,
        model_id=args.model_id,
        output_name=args.output_name,
        gpu=args.gpu,
        session=args.session,
        auth=args.auth,
        auto_stop=args.auto_stop,
    )
    return 0


def cmd_voice(args: argparse.Namespace) -> int:
    studio_dir = ensure_studio_dirs(Path(args.studio_dir).expanduser().resolve())
    _run_voice_stage(
        studio_dir=studio_dir,
        ref_audio=Path(args.ref_audio).expanduser().resolve(),
        ref_text=args.ref_text,
        script_path=Path(args.script).expanduser().resolve() if args.script else None,
        inline_text=args.text,
        style=args.style,
        instruct=args.instruct,
        denoise_ref=not args.no_denoise,
        model_id=args.model_id,
        job_id=args.job_id,
        gpu=args.gpu,
        session=args.session,
        auth=args.auth,
        auto_stop=args.auto_stop,
    )
    return 0


def cmd_video(args: argparse.Namespace) -> int:
    studio_dir = ensure_studio_dirs(Path(args.studio_dir).expanduser().resolve())
    _run_video_stage(
        studio_dir=studio_dir,
        avatar_path=Path(args.avatar).expanduser().resolve(),
        audio_path=Path(args.audio).expanduser().resolve(),
        chunk_seconds=args.chunk_seconds,
        bbox_shift=args.bbox_shift,
        subtitles=args.subtitles,
        subtitle_lang=args.subtitle_lang,
        job_id=args.job_id,
        gpu=args.gpu,
        session=args.session,
        auth=args.auth,
        auto_stop=args.auto_stop,
    )
    return 0


def file_signature(path: Path) -> str:
    """Stream the exact bytes, not file size or mtime, even for large input videos."""
    if not path.is_file() or not path.stat().st_size:
        raise ValueError(f"Missing or empty file: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fingerprint(*values: Any) -> str:
    return hashlib.sha256(json.dumps(values, ensure_ascii=False, sort_keys=True,
                                     allow_nan=False).encode()).hexdigest()


def read_checkpoint(path: Path) -> Dict[str, Any]:
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
        return entry if isinstance(entry, dict) and entry.get("schema") == 1 else {}
    except (OSError, ValueError):
        return {}


def save_checkpoint(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        json.dump({"schema": 1, **data}, stream, sort_keys=True)
    os.replace(stream.name, path)


def matches_cache(entry: Dict[str, Any], key: str, output: Path) -> bool:
    if not isinstance(entry, dict) or entry.get("input") != key:
        return False
    try:
        return entry.get("output") == file_signature(output)
    except (OSError, ValueError):
        return False


def download_atomic(session: str, remote: str, target: Path, auth: Optional[str]) -> str:
    """Never bless a file left over from an interrupted download."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
        staged = Path(scratch) / target.name
        colab_download(session, remote, staged, auth=auth)
        digest = file_signature(staged)
        os.replace(staged, target)
        return digest


def chunk_fingerprint(avatar: Path, audio: Path, seconds: int, shift: int) -> str:
    return fingerprint("chunk-v1", file_signature(avatar), file_signature(audio), audio.suffix.lower(),
                       seconds, shift, file_signature(REMOTE_DIR / "colab_lipsync_musetalk.py"))


def local_id(label: str) -> str:
    if (not re.fullmatch(r"[\w.-]{1,120}", label) or label.startswith(".")
            or label.endswith(".") or label.upper().split(".")[0] in
            {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
             *(f"LPT{i}" for i in range(1, 10))}):
        raise ValueError("Use a short filename stem for the job/asset, not a path.")
    return label


def pipeline_plan(args: argparse.Namespace, studio_dir: Path) -> Dict[str, Any]:
    """Pure local preflight. No VM queries, directory creation, credentials or file uploads."""
    if bool(args.avatar_video) == bool(args.avatar_image):
        raise ValueError("Provide exactly one of --avatar-video or --avatar-image.")
    if bool(args.script) == bool(args.text):
        raise ValueError("Provide exactly one of --script or --text.")
    if args.chunk_seconds < 1 or args.frames < 1 or args.steps < 1:
        raise ValueError("Chunk length, frame count and inference steps must be positive.")
    if args.resume and not args.job_id:
        raise ValueError("--resume requires a stable --job-id.")
    if args.avatar_name:
        local_id(args.avatar_name)
    if args.job_id:
        local_id(args.job_id)
    ref = Path(args.ref_audio).expanduser().resolve()
    media = Path(args.avatar_image or args.avatar_video).expanduser().resolve()
    source = file_signature(media)
    voice_ref = file_signature(ref)
    script = Path(args.script).expanduser().resolve().read_text(encoding="utf-8") if args.script else args.text
    script = script.strip()
    if not script:
        raise ValueError("The script is empty.")
    transcript = args.ref_text
    if not transcript and ref.with_suffix(".txt").exists():
        transcript = ref.with_suffix(".txt").read_text(encoding="utf-8").strip()
    prompt = args.avatar_prompt or MOTION_PRESETS[args.motion_preset]
    avatar_name = args.avatar_name or media.stem + "_loop"
    avatar = media if args.avatar_video else studio_dir / "02_avatars" / (avatar_name + ".mp4")
    jid = args.job_id or "untracked"
    voice = studio_dir / "04_outputs" / (jid + "_voice.wav")
    final = studio_dir / "04_outputs" / (jid + "_final.mp4")
    if final.resolve() in (media, ref) or voice.resolve() in (media, ref) or (args.avatar_image and avatar.resolve() in (media, ref)):
        raise ValueError("A pipeline output would overwrite a source. Choose another job or avatar name.")
    state_file = studio_dir / "05_tmp_chunks" / jid / "pipeline-v1.json"
    state = read_checkpoint(state_file) if args.resume else {}
    avatar_key = fingerprint(source, media.suffix.lower(), prompt, args.orientation, args.frames,
                             args.steps, args.guidance_scale, args.avatar_model_id,
                             file_signature(REMOTE_DIR / "colab_avatar_wan22.py"))
    voice_key = fingerprint(voice_ref, ref.suffix.lower(), transcript, script, args.style, args.no_denoise,
                            args.instruct if args.instruct is not None else STYLE_INSTRUCT_MAP.get(args.style, ""),
                            PIPELINE_VOICE_MODEL, file_signature(REMOTE_DIR / "colab_tts_cosyvoice3.py"))
    use_avatar = bool(args.avatar_video) or matches_cache(state.get("avatar", {}), avatar_key, avatar)
    use_voice = matches_cache(state.get("voice", {}), voice_key, voice)
    final_key = ""
    if use_avatar and use_voice:
        final_key = fingerprint(chunk_fingerprint(avatar, voice, args.chunk_seconds, args.bbox_shift),
                                args.subtitles, args.subtitle_lang)
    use_final = bool(final_key) and matches_cache(state.get("video", {}), final_key, final)
    stages = {"avatar": "provided" if args.avatar_video else ("reuse" if use_avatar else "run"),
              "voice": "reuse" if use_voice else "run",
              "video": "reuse" if use_final else "run"}
    uploads = []
    if not use_avatar:
        uploads.extend(["portrait", "motion prompt"])
    if not use_voice:
        uploads.extend(["reference recording", "transcript/instructions", "script"])
    if not use_final:
        uploads.extend(["avatar video", "narration", "any reusable video chunks"])
    return {"stages": stages, "uploads_if_executed": uploads, "state": state, "path": state_file,
            "avatar": avatar, "voice": voice, "video": final, "avatar_key": avatar_key,
            "voice_key": voice_key, "prompt": prompt, "media": media, "ref": ref}


PIPELINE_VOICE_MODEL = "FunAudioLLM/Fun-CosyVoice3-0.5B-2512"


def cmd_pipeline(args: argparse.Namespace) -> int:
    """Validate locally, reuse verified local stages, then start only the necessary remote work."""
    studio_dir = Path(args.studio_dir).expanduser().resolve()
    plan = pipeline_plan(args, studio_dir)
    stages = plan["stages"]
    if args.dry_run:
        print(json.dumps({"mode": "local-plan", "stages": stages, "gpu_requested": args.gpu,
                          "uploads_if_executed": plan["uploads_if_executed"],
                          "would_contact_colab": stages["video"] == "run",
                          "billing_estimate": None}, indent=2))
        return 0
    if stages["video"] == "reuse":
        print(f"[local] Verified final video: {plan['video']}. No VM started or stopped.")
        return 0
    ensure_studio_dirs(studio_dir)
    state = plan["state"]

    def remember(stage: str, key: str, output: Path) -> None:
        if args.job_id:
            state[stage] = {"input": key, "output": file_signature(output)}
            save_checkpoint(plan["path"], state)

    # Single owner for --auto-stop on the full pipeline, including interruptions.
    ensure_warm_gpu_session(args.session, gpu=args.gpu, auth=args.auth)
    try:
        avatar = plan["avatar"]
        if stages["avatar"] == "run":
            avatar = _run_avatar_stage(
                studio_dir=studio_dir, image_path=plan["media"], prompt=plan["prompt"],
                orientation=args.orientation, frames=args.frames, steps=args.steps,
                guidance_scale=args.guidance_scale, model_id=args.avatar_model_id,
                output_name=args.avatar_name, gpu=args.gpu, session=args.session,
                auth=args.auth, auto_stop=False)
            remember("avatar", plan["avatar_key"], avatar)
        voice = plan["voice"]
        if stages["voice"] == "run":
            voice = _run_voice_stage(
                studio_dir=studio_dir, ref_audio=plan["ref"], ref_text=args.ref_text,
                script_path=Path(args.script).expanduser().resolve() if args.script else None,
                inline_text=args.text, style=args.style, instruct=args.instruct,
                denoise_ref=not args.no_denoise, model_id=PIPELINE_VOICE_MODEL,
                job_id=f"{args.job_id}_voice" if args.job_id else None,
                gpu=args.gpu, session=args.session, auth=args.auth, auto_stop=False)
            remember("voice", plan["voice_key"], voice)
        key = fingerprint(chunk_fingerprint(avatar, voice, args.chunk_seconds, args.bbox_shift),
                          args.subtitles, args.subtitle_lang)
        final = _run_video_stage(
            studio_dir=studio_dir, avatar_path=avatar, audio_path=voice,
            chunk_seconds=args.chunk_seconds, bbox_shift=args.bbox_shift, subtitles=args.subtitles,
            subtitle_lang=args.subtitle_lang, job_id=args.job_id, gpu=args.gpu,
            session=args.session, auth=args.auth, auto_stop=False)
        remember("video", key, final)
        print(f"[PIPELINE COMPLETE] Final output: {final}")
    finally:
        if args.auto_stop:
            stop_session_safe(args.session, auth=args.auth)
        else:
            print("[NOTE] Check the remote session and billing; it may still be active.")
    return 0


def cmd_course(args: argparse.Namespace) -> int:
    """Prepare a local, review-gated multilingual course. Never contact Colab."""
    from course import process
    result = process(Path(args.manifest).expanduser().resolve(),
                     Path(args.studio_dir).expanduser().resolve(), args.approve, args.verify)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Colab Avatar Studio local orchestrator (All-L4+ Warm Session Edition)")
    p.add_argument("--studio-dir", default=str(DEFAULT_STUDIO_DIR), help="Local private asset directory")
    p.add_argument("--auth", default=None, choices=["oauth2", "adc"], help="Optional colab --auth override")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_course = sub.add_parser("course", help="Review and package local multilingual scenes without Colab")
    p_course.add_argument("manifest", help="Path to a course JSON file")
    mode = p_course.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Read-only scene and translation review plan (default)")
    mode.add_argument("--approve", metavar="REVIEW_DIGEST", help="Build the reviewed edition locally with FFmpeg")
    mode.add_argument("--verify", action="store_true", help="Verify the current edition and all learner/editor files")
    p_course.set_defaults(func=cmd_course)

    p_boot = sub.add_parser("bootstrap", help="Stage 0: Cross-platform pre-flight check & auto-install colab CLI (macOS/Win/Linux)")
    p_boot.add_argument("--install", action="store_true", help="Auto-install google-colab-cli via uv or pip if missing")
    p_boot.set_defaults(func=cmd_bootstrap)

    p_doc = sub.add_parser("doctor", help="Check CLI, Google auth, CU balance, sessions, and local studio")
    p_doc.add_argument("--init", action="store_true", help="Auto-create studio directories if missing")
    p_doc.add_argument("--json", action="store_true", help="Output JSON")
    p_doc.set_defaults(func=cmd_doctor)

    p_init = sub.add_parser("init", help="Initialize local private asset directory")
    p_init.set_defaults(func=cmd_init)

    p_inv = sub.add_parser("inventory", help="List local voices, avatars, scripts, and outputs")
    p_inv.add_argument("--json", action="store_true", help="Output JSON")
    p_inv.set_defaults(func=cmd_inventory)

    p_start = sub.add_parser("start", help="Provision and hold a warm L4+ session")
    p_start.add_argument("--gpu", default=DEFAULT_GPU, choices=ALLOWED_GPUS)
    p_start.add_argument("--session", default=DEFAULT_SESSION)
    p_start.add_argument("--timeout", type=int, default=180)
    p_start.set_defaults(func=cmd_start)

    p_st = sub.add_parser("status", help="Show live Colab usage, active sessions, and recent jobs")
    p_st.set_defaults(func=cmd_status)

    p_stop = sub.add_parser("stop-all", help="Shut down all active Colab sessions and verify 0.00/hr")
    p_stop.set_defaults(func=cmd_stop_all)

    p_open_rec = sub.add_parser("open-recorder", help="Open OS native Voice Recorder (macOS Voice Memos / Windows Sound Recorder) + 01_voices folder")
    p_open_rec.add_argument("--name", default="creator_voice")
    p_open_rec.add_argument("--transcript", default="")
    p_open_rec.add_argument("--port", type=int, default=0)
    p_open_rec.add_argument("--timeout", type=int, default=600)
    p_open_rec.add_argument("--no-open", action="store_true")
    p_open_rec.set_defaults(func=cmd_open_recorder)

    p_rec_ui = sub.add_parser("record-ui", help="Fallback browser voice recorder with mic selector (use when OS has no native recorder)")
    p_rec_ui.add_argument("--name", default="creator_voice", help="Output filename stem in 01_voices/")
    p_rec_ui.add_argument("--transcript", default="", help="Default text shown on the recorder page")
    p_rec_ui.add_argument("--port", type=int, default=0, help="Local port (0 = auto free port)")
    p_rec_ui.add_argument("--timeout", type=int, default=600, help="Wait timeout in seconds (default 600s)")
    p_rec_ui.add_argument("--no-open", action="store_true", help="Print URL without auto-opening browser")
    p_rec_ui.set_defaults(func=cmd_record_ui)

    p_mics = sub.add_parser("list-mics", help="List available local microphone devices (macOS AVFoundation)")
    p_mics.set_defaults(func=cmd_list_mics)

    p_rec = sub.add_parser("record-voice", help="Record reference voice directly from Mac microphone into 01_voices/")
    p_rec.add_argument("--name", default="my_voice")
    p_rec.add_argument("--device", default="1")
    p_rec.add_argument("--duration", type=int, default=15)
    p_rec.add_argument("--transcript", default="")
    p_rec.set_defaults(func=cmd_record_voice)

    p_av = sub.add_parser("avatar", help="Stage 3B: Turn portrait photo into looping avatar video via Wan2.2 (L4+)")
    p_av.add_argument("--image", required=True)
    p_av.add_argument("--motion-preset", default="chatty", choices=list(MOTION_PRESETS.keys()), help="Built-in motion/posture context preset")
    p_av.add_argument("--prompt", default="", help="Custom motion/posture prompt (overrides --motion-preset)")
    p_av.add_argument("--orientation", default="portrait", choices=["portrait", "landscape"])
    p_av.add_argument("--frames", type=int, default=81)
    p_av.add_argument("--steps", type=int, default=35)
    p_av.add_argument("--guidance-scale", type=float, default=5.0)
    p_av.add_argument("--model-id", default="Wan-AI/Wan2.2-TI2V-5B-Diffusers", help="Default 5B (L4); upgrade to Wan-AI/Wan2.2-I2V-A14B-Diffusers on A100/G4")
    p_av.add_argument("--output-name", default=None)
    p_av.add_argument("--gpu", default=DEFAULT_GPU, choices=ALLOWED_GPUS)
    p_av.add_argument("--session", default=DEFAULT_SESSION)
    p_av.add_argument("--auto-stop", action="store_true", help="Shut down VM immediately after finishing (default: keep warm)")
    p_av.set_defaults(func=cmd_avatar)

    p_voice = sub.add_parser("voice", help="Stage 2: Clone voice with Fun-CosyVoice 3 (L4+)")
    p_voice.add_argument("--ref-audio", required=True)
    p_voice.add_argument("--ref-text", default="")
    p_voice.add_argument("--script", default="")
    p_voice.add_argument("--text", default="")
    p_voice.add_argument("--style", default="mandarin", choices=list(STYLE_INSTRUCT_MAP.keys()))
    p_voice.add_argument("--instruct", default=None)
    p_voice.add_argument("--no-denoise", action="store_true", help="Disable FFmpeg highpass/denoise on reference audio")
    p_voice.add_argument("--model-id", default="FunAudioLLM/Fun-CosyVoice3-0.5B-2512")
    p_voice.add_argument("--gpu", default=DEFAULT_GPU, choices=ALLOWED_GPUS)
    p_voice.add_argument("--session", default=DEFAULT_SESSION)
    p_voice.add_argument("--job-id", default=None)
    p_voice.add_argument("--auto-stop", action="store_true", help="Shut down VM immediately after finishing (default: keep warm)")
    p_voice.set_defaults(func=cmd_voice)

    p_vid = sub.add_parser("video", help="Stage 4: Render 2A lip-sync video via MuseTalk 1.5 with 60s chunks (L4+)")
    p_vid.add_argument("--avatar", required=True)
    p_vid.add_argument("--audio", required=True)
    p_vid.add_argument("--chunk-seconds", type=int, default=60)
    p_vid.add_argument("--bbox-shift", type=int, default=0)
    p_vid.add_argument("--subtitles", action="store_true")
    p_vid.add_argument("--subtitle-lang", default="zh")
    p_vid.add_argument("--gpu", default=DEFAULT_GPU, choices=ALLOWED_GPUS)
    p_vid.add_argument("--session", default=DEFAULT_SESSION)
    p_vid.add_argument("--job-id", default=None)
    p_vid.add_argument("--auto-stop", action="store_true", help="Shut down VM immediately after finishing (default: keep warm)")
    p_vid.set_defaults(func=cmd_video)

    p_pipe = sub.add_parser("pipeline", help="Run full end-to-end (optional avatar -> voice -> video) on ONE warm L4+ session")
    p_pipe.add_argument("--dry-run", action="store_true", help="Local JSON plan, no Colab or file writes")
    p_pipe.add_argument("--resume", action="store_true", help="Reuse SHA-256 checked stages of --job-id")
    p_pipe.add_argument("--ref-audio", required=True)
    p_pipe.add_argument("--ref-text", default="")
    p_pipe.add_argument("--script", default="")
    p_pipe.add_argument("--text", default="")
    p_pipe.add_argument("--style", default="mandarin", choices=list(STYLE_INSTRUCT_MAP.keys()))
    p_pipe.add_argument("--instruct", default=None)
    p_pipe.add_argument("--no-denoise", action="store_true")
    p_pipe.add_argument("--avatar-video", default="", help="Existing looping avatar .mp4 (skips Wan2.2)")
    p_pipe.add_argument("--avatar-image", default="", help="Portrait image to turn into looping avatar via Wan2.2")
    p_pipe.add_argument("--avatar-name", default=None)
    p_pipe.add_argument("--avatar-model-id", default="Wan-AI/Wan2.2-TI2V-5B-Diffusers")
    p_pipe.add_argument("--motion-preset", default="chatty", choices=list(MOTION_PRESETS.keys()))
    p_pipe.add_argument("--avatar-prompt", default="", help="Custom motion/posture prompt (overrides --motion-preset)")
    p_pipe.add_argument("--orientation", default="portrait", choices=["portrait", "landscape"])
    p_pipe.add_argument("--frames", type=int, default=81)
    p_pipe.add_argument("--steps", type=int, default=35)
    p_pipe.add_argument("--guidance-scale", type=float, default=5.0)
    p_pipe.add_argument("--chunk-seconds", type=int, default=60)
    p_pipe.add_argument("--bbox-shift", type=int, default=0)
    p_pipe.add_argument("--subtitles", action="store_true")
    p_pipe.add_argument("--subtitle-lang", default="zh")
    p_pipe.add_argument("--gpu", default=DEFAULT_GPU, choices=ALLOWED_GPUS)
    p_pipe.add_argument("--session", default=DEFAULT_SESSION)
    p_pipe.add_argument("--job-id", default=None)
    p_pipe.add_argument("--auto-stop", action="store_true", help="Shut down VM automatically after pipeline completes (default: keep warm & ask user)")
    p_pipe.set_defaults(func=cmd_pipeline)

    return p


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\n[INTERRUPTED] Operation cancelled by user.", file=sys.stderr, flush=True)
        return 130
    except (RuntimeError, OSError, ValueError) as exc:
        if os.environ.get("COLAB_AVATAR_DEBUG") == "1":
            raise
        print(f"\n[ERROR] {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
