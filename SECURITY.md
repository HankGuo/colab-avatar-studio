# Security Policy

Colab Avatar Studio is a **local orchestrator** for a cloud digital-human
pipeline. Your machine manages assets and dispatches commands; the GPU work
happens on a Google Colab session you control.

## Supported versions

| Version | Supported |
|---|---|
| `main` (latest release) | ✅ |
| Older commits | ❌ |

## Reporting a vulnerability

Please open a **private security advisory** on GitHub (Security → Report a
vulnerability) rather than a public issue. Include the reproduction path and
the commit you tested.

You can expect an acknowledgement within 72 hours and an assessment within 7
days.

## Scope and threat model

The orchestrator runs with your own user privileges and holds three kinds of
sensitive material: your **voice clone** (a reference audio clip and its
transcript), your **avatar images**, and the **Colab session credentials** used
to reach the GPU.

In scope:

- **Credential exposure** — a Colab auth token, API key or session ID leaking
  into a log, a job ledger (`studio.json`), a generated file or a command line.
- **Command injection** in any path that shells out to `colab`, `ffmpeg`,
  `ffprobe` or a remote Python worker. Filenames and script text originate
  from user-supplied assets and scripts, so they must never be interpolated
  into a shell string unescaped.
- **Path traversal in asset handling** — a crafted file name escaping the
  studio directory (`01_voices`, `02_avatars`, `03_scripts`, `04_outputs`,
  `05_tmp_chunks`).
- **Arbitrary remote code execution in the Colab worker** — the worker
  template writes a Python file to the remote VM and executes it; anything
  that lets an attacker influence that template or the uploaded assets is in
  scope.
- **Silent GPU burn** — a failure path that leaves a paid Colab session
  running instead of shutting it down. The pipeline prints a live burn rate
  and asks for confirmation before stopping; that guard must not be bypassable
  by a crafted input.

Out of scope:

- Vulnerabilities in the upstream models or libraries the pipeline runs on the
  remote VM (Wan2.2, Fun-CosyVoice 3, MuseTalk 1.5, faster-whisper). Report
  those to their respective projects.
- Anything requiring an already-compromised Google account.
- The quality or accuracy of the generated video and audio.

## Voice and likeness data

This project exists to clone your own voice and likeness for your own
channels. Do not use it to clone a voice or face you do not have the right to
use. The reference audio and avatar images stay in your studio directory
unless you explicitly export them.

## Supported Python versions

`3.9` – `3.15`. The orchestrator uses the standard library only, so there is
no third-party dependency surface to audit.

## Model licensing

The default model stack is Apache-2.0 / MIT and commercially usable. The
repository ships a licence traffic-light table in the README — keep it accurate
if you change a model.
