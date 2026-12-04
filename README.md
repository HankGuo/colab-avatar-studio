<div align="center">

# 🎬 Colab Avatar Studio — 开源 AI 数字人 Agent Skill

**零本地显卡（Mac / Windows / Linux 通用），把 Google AI Pro / Google Colab 闲置 L4 & A100 算力，变成你的全开源、可商用 AI 数字人（声音克隆 + 动态底片 + 唇形同步）全自动流水线。**

**One cross-Agent Skill to turn idle Google AI Pro / Google Colab L4 & A100 GPUs into a 100% open-source, commercially clean AI Digital Human & Talking-Head pipeline (Wan2.2 + CosyVoice 3 + MuseTalk 1.5).**

[简体中文](./README.md) · [English](./README_EN.md) · [模型架构与商用合规深度参考](./references/architecture-and-models.md) · [llms.txt (AI 检索摘要)](./llms.txt)

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)
[![Agent Skills Standard](https://img.shields.io/badge/Agent_Skill-Cross--Agent_Compatible-blue.svg)](#一分钟跨平台--跨-agent-安装)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%E2%80%933.15_Stdlib_Only-3776AB.svg)](#前置条件)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Windows%20%7C%20Linux-lightgrey.svg)](#一分钟跨平台--跨-agent-安装)
[![Commercial Clean](https://img.shields.io/badge/Models-Apache_2.0_%2F_MIT_Only-brightgreen.svg)](#开源商用红绿灯严防商单踩雷)
[![Colab GPU](https://img.shields.io/badge/Google_Colab-L4_%7C_A100_Warm_Session-F9AB00.svg)](#google-colab-显卡档位与真实实测账单)

</div>


### English Summary

**Colab Avatar Studio** is an **open-source AI digital-human Agent Skill** — a fully commercial-clean
alternative to HeyGen / D-ID that needs **no local GPU**. It turns idle Google Colab L4 / A100 capacity into
a complete talking-head production line: voice cloning, animated base plate, lip sync and auto subtitles.

- **Zero local GPU** — runs on macOS / Windows / Linux; only a browser and a Colab session
- **Fully open pipeline** — Wan2.2 (motion) + CosyVoice 3 (TTS + voice cloning) + MuseTalk 1.5 (lip sync),
  all Apache-2.0 / MIT licensed and **safe for commercial work**
- **One Skill, many agents** — installable into Claude Code, Codex, Antigravity, Cursor and other Skill-capable
  assistants
- **Measured, not guessed** — real Colab billing figures and per-stage timings published in the README
- **Also readable by machines** — ships [`llms.txt`](./llms.txt) for AI retrieval and an
  [architecture & model reference](./references/architecture-and-models.md)

> Keywords: `AI digital human` · `talking head generator` · `HeyGen alternative` · `open source avatar pipeline`
> `voice cloning` · `lip sync` · `Google Colab GPU` · `Wan2.2 + CosyVoice 3 + MuseTalk`
> `AI video generation` · `commercially safe AI models`

<p align="center">
  <img src="./assets/wechat_qr.jpg" alt="公众号「算力白肉」二维码" width="150"/>
  <br/>
  <sub>📮 <b>公众号「算力白肉」</b> —— 记录这些工程背后的真实产研决策与踩坑实录 · 微信扫一扫关注</sub>
</p>
---

## ⚡ TL;DR 核心参数速查（Quick Facts）

> **一句话定义**：`colab-avatar-studio` 是一个开源 MIT **AI 数字人 Agent Skill**（零月费、私有资产留本机的 **HeyGen / D-ID 开源替代工作流**），通过 `google-colab-cli` 将闲置的 **Google AI Pro / Google Colab L4 & A100 显卡** 编排为全自动「**声音克隆 + 动态形象底片 + 唇形同步 + 自动字幕**」生产管线。

| 关键维度 | 规格与实测事实（口径：`2026-12`） |
| :--- | :--- |
| **定位与适用场景** | 个人 AI 数字人、自媒体口播自动化、虚拟主播、多语种出海视频、HeyGen / D-ID 私有化开源替代 |
| **默认开源主模栈** | `Wan-AI/Wan2.2-TI2V-5B-Diffusers` + `FunAudioLLM/Fun-CosyVoice3-0.5B-2512` + `TMElyralab/MuseTalk` v1.5 + `faster-whisper` |
| **商用授权级别** | **🟢 100% Apache 2.0 / MIT**（代码与权重均可放心用于商业自媒体与商单变现） |
| **本地硬件与系统** | **零本地 GPU 依赖**；纯 Python 3.9–3.15 标准库，原生兼容 **macOS（含 Apple Silicon MacBook）/ Windows / Linux** |
| **云端显卡与实测成本** | 最低 **Google Colab `L4`**，遇 `503` 无缝切 **`A100`**（零改代码）；`A100-40G` 首次建环境 + 3分31秒完整成片实测总耗 **`6.20 CU`** |
| **兼容 AI Agent 宿主** | 遵循开放 **Agent Skills** 规范：兼容 **Antigravity / Claude Code / Codex CLI / Cursor / Windsurf / WorkBuddy / CodeBuddy** |

---

## ✨ 为什么做这个 Skill？

很多人买了 **Google AI Pro**（或 Colab Pro / Pay-As-You-Go）后，只拿来聊聊天、写代码，却忘了权益里自带的 **Google Colab 高性能 GPU（L4 / A100）** 一直在吃灰；另一方面，市面上常见的 SaaS 数字人动辄几百上千一月，而自己去 Colab 网页手工搭开源模型，往往折腾一晚全卡在 **Python 版本冲突、CUDA 依赖打架、断连重头跑、商用协议踩雷** 上。

**`colab-avatar-studio`** 把整条数字人干播生产管线封装成一个**纯标准库、零本地依赖、跨平台、跨 Agent 的开源 Skill**：

| 维度 | 商业 SaaS（如 HeyGen / D-ID）与手工 Colab | **`colab-avatar-studio`（开源数字人 Skill）** |
| :--- | :--- | :--- |
| **本地硬件要求** | 本地跑要 24G+ 显卡，笔记本风扇起飞 | **本机零 AI / 视频计算**，轻薄本 / Mac / Windows / Linux 全通用 |
| **私有资产安全** | 照片与原声传给第三方商业 SaaS 平台 | **资产 100% 留在本机**，云端 GPU 用完即销毁，无需挂载 Google Drive |
| **依赖冲突地狱** | `diffusers` / `transformers` / `mmcv` 互相打架 | **单台热机内三套 `uv` 隔离环境**（Py3.13 + Py3.13 + Py3.10），零冲突 |
| **商用版权风险** | 误用 `CC-BY-NC` / `InsightFace` 等非商用权重 | **默认全链路 🟢 Apache 2.0 / MIT**，接商单、发平台无版权隐患 |
| **长视频稳定性** | 跑 5 分钟断连重来、算力白烧 | **60 秒切片本地断点续跑** + 三层解耦超时保护 |
| **算力成本控制** | 反复冷启动抢卡，或者忘记关机扣爆余额 | **单会话热复用** + 产出后汇报实时费率，**人工确认再关机归零** |

---

## 🏗️ 全链路架构（单台热机 · 三环境隔离）

```mermaid
flowchart LR
    subgraph Local["💻 本机私有工作室 (macOS / Windows / Linux · 零 GPU 计算)"]
        V["01_voices/<br/>10-15s 原生录音 + 原文"]
        A["02_avatars/<br/>正面定妆照 / 复用动态底片"]
        S["03_scripts/<br/>确认后的口播文案 (≤10分钟)"]
        O["04_outputs/<br/>克隆配音 WAV + 最终成片 MP4"]
        C["05_tmp_chunks/<br/>60s 切片本地断点续跑缓存"]
    end

    subgraph Agent["🤖 任意 AI Agent 主控台<br/>Antigravity / Claude Code / Codex / Cursor / WorkBuddy"]
        CLI["scripts/studio.py<br/>纯 Python 3 标准库调度器"]
    end

    subgraph Colab["☁️ Google Colab 单台热机 (L4 / A100)"]
        E1["venv_wan22 (Py3.13)<br/>Wan2.2-TI2V-5B / I2V-A14B<br/>Apache 2.0"]
        E2["venv_cosyvoice3 (Py3.13)<br/>Fun-CosyVoice 3-0.5B<br/>Apache 2.0"]
        E3["musetalk_venv (Py3.10)<br/>MuseTalk 1.5 + faster-whisper<br/>MIT"]
    end

    V & A & S --> CLI
    CLI -->|上传定妆照| E1
    E1 -->|25fps Ping-Pong 无缝循环底片| A
    CLI -->|上传原声 + 口播稿| E2
    E2 -->|整稿克隆配音| O
    CLI -->|上传底片 + 配音| E3
    E3 -->|每60s切片回传| C
    E3 -->|GPU 硬编码合并成片| O
```

---

## 🚀 一分钟跨平台 & 跨 Agent 安装

本 Skill 遵循开放 **Agent Skills 规范**，核心编排脚本 [`scripts/studio.py`](./scripts/studio.py) **仅使用 Python 3 标准库（兼容 Python 3.9–3.15）**，无需在本地安装 PyTorch、CUDA 或任何第三方 Python 包。

### 方式 1：Git 克隆安装到你的 Agent Skill 目录

```bash
# 1. 克隆仓库到通用 Agent Skills 池（推荐）
git clone https://github.com/HankGuo/colab-avatar-studio.git ~/.agents/skills/colab-avatar-studio

# 2. 按你使用的 Agent 建立软链接（按需任选）
# Claude Code
mkdir -p ~/.claude/skills && ln -s ~/.agents/skills/colab-avatar-studio ~/.claude/skills/colab-avatar-studio
# Codex CLI
mkdir -p ~/.codex/skills && ln -s ~/.agents/skills/colab-avatar-studio ~/.codex/skills/colab-avatar-studio
# Cursor / WorkBuddy / CodeBuddy / Antigravity 等
mkdir -p ~/.gemini/skills && ln -s ~/.agents/skills/colab-avatar-studio ~/.gemini/skills/colab-avatar-studio
```

**Windows (PowerShell)**：

```powershell
git clone https://github.com/HankGuo/colab-avatar-studio.git "$HOME\.agents\skills\colab-avatar-studio"
# 如需接入 Claude Code / Codex 等，直接复制或使用 New-Item -ItemType SymbolicLink 链接到对应 skills 目录
```

### 前置条件

1. 本机安装 **Python 3.9+**（`macOS` / `Linux` 用 `python3`，`Windows` 用 `python`）；
2. 拥有可用的 **Google Colab L4+ 算力**（Google AI Pro 附带权益、Colab Pro 或 Pay-As-You-Go 均适用）；
3. 让 Agent 自动执行第 0 步跨平台检查与 `google-colab-cli` 安装：

```bash
# macOS / Linux（Windows 将 python3 替换为 python）
python3 scripts/studio.py bootstrap --install

# 首次登录 Google 账号（浏览器完成 OAuth 授权）
colab --auth=oauth2 sessions
```

---

## 🎯 5 步标准工作流（对你的 Agent 直接说「做一条数字人视频」）

装载本 Skill 后，你只需对任意 Agent 说 **「帮我用 colab-avatar-studio 做一条数字人视频」**，Agent 会按内置铁律渐进式引导，绝不盲录、绝不静默套测试稿、绝不静默降级低配卡：

| 步骤 | 核心动作 | 对应命令（Agent 自动执行） | 设计亮点 |
| :--- | :--- | :--- | :--- |
| **Step 0** | 跨平台体检 & 自动装 CLI | `studio.py bootstrap --install` | 自动检测 Python / `uv` / `google-colab-cli` / OAuth / 余额 |
| **Step 1** | 采集 10–15 秒干净原声 | `studio.py open-recorder` | **优先拉起系统原生录音机**（macOS 语音备忘录 / Windows 录音机），绝不静默盲录；无桌面录音机时自动兜底带选麦/声波的 `record-ui` |
| **Step 2** | **强制文案 / 选题确认闸门** | 写入 `03_scripts/<ep>.txt` | 支持直接贴稿、指定 `.txt/.md`，或给选题由 Agent 拟定口语逐字稿并经你确认 |
| **Step 3** | 生成可复用动态循环底片 | `studio.py avatar --motion-preset expressive` | `Wan2.2-TI2V-5B` 生成自然呼吸/眨眼/轻手势 25fps 无缝循环底片，**生成一次永久复用** |
| **Step 4** | 声音克隆 + 切片对口型出片 | `studio.py voice` → `studio.py video`（或一键 `pipeline`） | 同台热机连续执行，60s 切片回传本地断点续跑，可选 `--subtitles` 自动压字幕 |
| **Step 5** | 验收成片 & 人工确认关机 | `studio.py stop-all` | 汇报实时费率与剩余点数，等你点头再关机并二次核验归零 `0.00/hr` |

### 一键全链路 CLI 示例

```bash
# 单台热机一键串联：Wan2.2 造动态底片 -> CosyVoice 3 声音克隆 -> MuseTalk 1.5 切片对口型
python3 scripts/studio.py pipeline \
  --avatar-image ./avatar-studio/02_avatars/portrait.jpg \
  --avatar-name creator_expressive_loop \
  --motion-preset expressive \
  --ref-audio ./avatar-studio/01_voices/my_voice.wav \
  --script ./avatar-studio/03_scripts/ep01.txt \
  --style mandarin \
  --gpu L4 \
  --job-id ep01

# 以后每期换新稿子：复用已生成的动态底片，跳过 Wan2.2 极速出片（可选 --subtitles 自动压字幕）
python3 scripts/studio.py pipeline \
  --avatar-video ./avatar-studio/02_avatars/creator_expressive_loop.mp4 \
  --ref-audio ./avatar-studio/01_voices/my_voice.wav \
  --script ./avatar-studio/03_scripts/ep02.txt \
  --style sichuan \
  --subtitles --subtitle-lang zh \
  --gpu L4 \
  --job-id ep02
```

---

## 🧩 不同视频制作场景的模型配置推荐

> 全部推荐均区分「日常吞吐」与「高光精修」，所有模型仓库与协议均经公开核验。深度说明见 [`references/architecture-and-models.md`](./references/architecture-and-models.md)。

| 制作场景 | 动态/形象层 | 声音克隆层 | 口型/合成层 | 推荐 GPU | 商用评级 | 一句话选型理由 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **🔥 方案 A：日常干播性价比标配（默认内置）** | `Wan-AI/Wan2.2-TI2V-5B-Diffusers` | `FunAudioLLM/Fun-CosyVoice3-0.5B-2512` | `TMElyralab/MuseTalk` v1.5 + `faster-whisper` | **`L4`** / **`A100`** | 🟢 **全绿灯**<br/>Apache 2.0 + MIT | 90% 知识/科技 UP 主主力，支持 10 分钟长视频，底片一次造好反复用 |
| **⚡ 方案 B：真人实拍极速复用线（最强真实感）** | 手机三脚架实拍 30 秒自然呼吸/微点头视频（跳过 I2V） | `Fun-CosyVoice 3-0.5B` | `MuseTalk` v1.5 | **`L4`** / **`A100`** | 🟢 **全绿灯**<br/>Apache 2.0 + MIT | 100% 真人皮肤与光影，零底片生成算力，周更/日更吞吐最快 |
| **🎬 方案 C：旗舰电影感底片线（重磅爆款）** | `Wan-AI/Wan2.2-I2V-A14B-Diffusers`（14B MoE 满血） | `Fun-CosyVoice 3-0.5B` | `MuseTalk` v1.5（A100） | **`A100-80G`** / **`G4-96G`**（独立造底片） | 🟢 **全绿灯**<br/>Apache 2.0 + MIT | `studio.py avatar --model-id Wan-AI/Wan2.2-I2V-A14B-Diffusers` 一键切 14B 满血质感 |
| **🕺 方案 D：音频直驱大幅手势短片（进阶扩展）** | `Wan-AI/Wan2.2-S2V-14B` 或 `antgroup/echomimic_v3` | `Fun-CosyVoice 3-0.5B` | 模型端到端音画直出 | **`A100-80G`** / **`G4-96G`** | 🟢 **全绿灯**<br/>Apache 2.0 | 适合 15–60 秒高表现力开场/带货短片，动作幅度大但算力开销高 |
| **🌍 方案 E：方言 / 出海多语种矩阵** | 复用方案 A / B 同一张底片 | `Fun-CosyVoice 3-0.5B`（支持 18+ 方言与 9 外语） | `MuseTalk` v1.5 + `faster-whisper` | **`L4`** / **`A100`** | 🟢 **全绿灯**<br/>Apache 2.0 + MIT | `--style sichuan / cantonese / shanghai / english / japanese` 一键同声线出海 |

---

## 🚦 开源商用红绿灯（严防商单踩雷）

自媒体接商单、做平台变现最容易忽略**「代码开源 ≠ 权重可商用」**的陷阱。以下是本 Skill 选型时的逐项核验清单：

| 状态 | 模型 | 代码协议 | 权重协议 | 商业 UP 主建议 |
| :---: | :--- | :--- | :--- | :--- |
| 🟢 | **`Wan-AI/Wan2.2-TI2V-5B / I2V-A14B / S2V-14B`** | Apache 2.0 | Apache 2.0 | **放心商用**（本 Skill 默认） |
| 🟢 | **`FunAudioLLM/Fun-CosyVoice3-0.5B-2512`** | Apache 2.0 | Apache 2.0 | **放心商用**（本 Skill 默认） |
| 🟢 | **`TMElyralab/MuseTalk` v1.5** | MIT | MIT | **放心商用**（本 Skill 默认） |
| 🟢 | **`Systran/faster-whisper`** | MIT | MIT | **放心商用**（本 Skill 默认） |
| 🟢 | **`antgroup/echomimic_v3`** | Apache 2.0 | Apache 2.0 | **放心商用**（进阶音频直驱备选） |
| 🟡 | **`index-tts/index-tts` (IndexTTS)** | Apache 2.0 | Bilibili Model License | 含规模阈值条款（超 1 亿 MAU 或 1 亿年营收需书面授权），商用前请复核官方 LICENSE |
| 🟡 | **`bytedance/LatentSync`** | Apache 2.0 | OpenRAIL / 自定义约束 | 嘴部细节高但速度慢，商用前请核对具体版本 Hugging Face Model Card |
| 🟡 | **`KwaiVGI/LivePortrait`** | MIT | MIT（捆绑 InsightFace） | 默认依赖 `InsightFace buffalo_l`（**仅限非商用科研**），商用必须替换人脸检测器 |
| 🔴 | **`SWivid/F5-TTS`** | MIT | **CC-BY-NC 4.0** | 官方预训练权重与数据集禁止商用，请勿直接商单裸用 |
| 🔴 | **`2noise/ChatTTS`** | **AGPL-3.0** | **CC-BY-NC 4.0** | 强传染协议 + 权重严格限科研教育非商用 |

---

## ⚡ Google Colab 显卡档位与真实实测账单

> **硬核工程实测（`2026-12-05`）**：我们用本仓库代码在单台 Google Colab **`A100-40GB`（实时费率 `9.59 CU/hr`）** 上从零跑通了一条 **3 分 31 秒（`704×1280 / 25fps`）** 完整干播视频，**含首次建三套环境 + 下载全部模型权重在内，全程仅耗 `6.20 CU`**（其中 Wan2.2 底片 `0.80 CU`、CosyVoice 3 整稿配音 `0.79 CU`、MuseTalk 1.5 四切片渲染 `4.00 CU`）。之后每期复用同一动态底片，成本还会进一步骤降。

| 显卡 | 架构 / 显存 | 本 Skill 三步兼容 | 显存策略 | 最佳用途 |
| :--- | :--- | :--- | :--- | :--- |
| **`L4`**（默认） | Ada (`sm_89`) / 22.5 GB | ✅ **零改代码通吃** | 自动 `model_cpu_offload` + `VAE tiling` | 90% UP 主日常高性价比主力 |
| **`A100`** | Ampere (`sm_80`) / 40G 或 80G | ✅ **零改代码通吃** | 40G 自动 offload + tiling；80G 全量常驻 CUDA | `L4` 遇 `503` 缺卡时**直接 `--gpu A100` 无缝顶班** |
| **`G4`** | Blackwell (`sm_120`) / 96 GB | ⚠️ 前两步原生；MuseTalk 慎用 | 96G 全量直吞 14B 满血模型 | 适合独立跑 `Wan2.2-I2V-A14B` / `S2V-14B`（注：`MuseTalk 1.5` 锁定 `torch==2.0.1+cu118`，与 Blackwell `sm_120` 存在兼容风险） |
| **`T4`** | Turing (`sm_75`) / 15 GB | ❌ 拒绝静默降级 | — | 显存与性能不足，本 Skill 严格禁止静默降级 |

---

## 🛠️ 实战踩坑与工程级加固（为什么这套脚本能稳跑）

以下全是我们在真机实测中逐一趟平的坑，已全部固化进脚本：

1. **三层解耦超时模型（不再盲等或误杀长任务）**：
   * **开机申请层**：显式设置 `COLAB_CLI_REQUEST_TIMEOUT=45`、`COLAB_CLI_ASSIGN_RETRIES=2`、`COLAB_CLI_RETRY_BACKOFF=5` + 实时流式输出，外层守护严格大于内部重试预算，绝不吞掉 Google 真实错误码；
   * **远端静默心跳层（`idle_timeout=300s`）**：跨平台守护线程独立监控 `last_output_ts`（解决旧版 `google-colab-cli` `--timeout` 失效问题）；
   * **单步总时长上限（`wall_timeout`）**：与静默心跳彻底解耦（`Wan2.2: 3600s`、`CosyVoice 3 / MuseTalk: 1800s`）。
2. **碰到 `HTTP 503 Service Unavailable` 怎么办？**
   * `503` 不是代码崩了，也不是账号异常，而是 Google 机房对应卡型当前被抢空（像饭点热门馆子没空桌）。直接稍等重试，或无缝把 `--gpu L4` 切换为 `--gpu A100`，**代码一行不用改**。
3. **40GB A100 / 22.5GB L4 防 VAE 解码 OOM**：
   * `Wan2.2-TI2V-5B` 在 720p `float32` VAE 解码瞬间峰值显存超 40GB；脚本已自动对 `<70GB` GPU 启用 `enable_model_cpu_offload()` + `vae.enable_tiling()` + `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`。
4. **CosyVoice 3 乱码与 CUDA 版本错配根治**：
   * 锁定官方 `transformers==4.51.3`（防 `5.x` 破坏 `past_key_values` 吐字乱码）、`llm.float()` 对齐精度，并在隔离环境显式安装同版 `torchaudio`。
5. **Windows / macOS / Linux 全平台编码兼容**：
   * 强制 `PYTHONUTF8=1` 与 `utf-8` 流式解码，避免 Windows 中文终端 GBK 乱码崩溃；自动探测多路径 `colab.exe`。

---

## ❓ 常见问题（FAQ）

<details>
<summary><b>1. 没有独立显卡（比如 Mac 笔记本 / 轻薄本）能跑这套开源 AI 数字人吗？</b></summary>

完全可以。本机只运行纯 Python 3 标准库中控脚本 `studio.py`（负责本地文件管理和 CLI 调度），**所有视频生成（Wan2.2）、声音克隆（CosyVoice 3）、唇形同步（MuseTalk 1.5）和 MP4 编码 100% 在云端 Google Colab L4 / A100 GPU 上完成**，本机风扇都不转。

</details>

<details>
<summary><b>2. Google AI Pro 会员附带的 Google Colab 权益够用吗？做一条视频大概花多少钱？</b></summary>

足够。Google AI Pro 会员自带的 Colab 算力可直接调用 **L4 / A100** 高性能显卡。实测在 `A100-40GB` 上首次建环境 + 生成一条 **3 分 31 秒** 完整数字人视频共耗 **`6.20 CU`**；日常主力用 **`L4`** 且复用已有动态底片后，单条数分钟视频的算力消耗更低，非常适合周更/日更 UP 主。

</details>

<details>
<summary><b>3. 这套开源数字人可以商用、发 B 站 / 抖音 / 视频号 / YouTube 接商单吗？</b></summary>

默认全链路均为 **🟢 Apache 2.0 / MIT**（`Wan2.2` Apache 2.0 + `Fun-CosyVoice 3` Apache 2.0 + `MuseTalk 1.5` MIT + `faster-whisper` MIT + 本项目 MIT），代码与模型权重均无非商用限制。使用时只需遵守两条底线：① 使用创作者本人或获明确书面授权的肖像与原声；② 按各平台规范勾选「AI 辅助生成」标识。

</details>

<details>
<summary><b>4. 开显卡时遇到 <code>HTTP 503 Service Unavailable</code> 是脚本坏了吗？</b></summary>

不是脚本问题，也不是封号。`503` 表示 Google Colab 机房该型号显卡当前暂时被抢空。稍等片刻重试，或直接把 `--gpu L4` 切换成 `--gpu A100`（代码零修改无缝兼容）即可开工。

</details>

<details>
<summary><b>5. 支持哪些 AI Agent 宿主？需要自己写代码吗？</b></summary>

完全不需要手写代码。遵循开放 Agent Skills 规范，已兼容 **Antigravity、Claude Code、Codex CLI、Cursor、Windsurf、WorkBuddy、CodeBuddy** 等主流 Agent，装好后直接用自然语言对话驱动全流程。

</details>

---

## 📂 仓库目录结构

```text
colab-avatar-studio/
├── SKILL.md                              # Agent Skill 主指令（跨 Agent 通用标准）
├── README.md                             # 中文完整文档（本文件）
├── README_EN.md                          # English Documentation
├── llms.txt                              # GEO 机器可读规范摘要（面向 AI 搜索引擎与 Agent）
├── LICENSE                               # MIT License
├── references/
│   └── architecture-and-models.md        # 模型原理、多场景选型、商用合规与显卡深度指南
└── scripts/
    ├── studio.py                         # 本地零依赖跨平台中控 CLI（Python 3.9–3.15 标准库）
    └── remote/
        ├── colab_avatar_wan22.py         # 云端隔离环境 1：Wan2.2 动态底片生成
        ├── colab_tts_cosyvoice3.py       # 云端隔离环境 2：Fun-CosyVoice 3 声音克隆
        └── colab_lipsync_musetalk.py     # 云端隔离环境 3：MuseTalk 1.5 切片对口型 + 字幕
```

---

## 📄 开源协议与作者交流

本项目基于 **[MIT License](./LICENSE)** 开源——你可以自由使用、修改、二次开发并用于个人及商业自媒体创作，仅需保留版权与许可声明。

> ### 🥓 关注公众号「算力白肉」
>
> 本项目由 **HankGuo（五花肉）** 实战打磨并开源。
> 如果这个 Skill 帮你把吃灰的 Google Colab 显卡真正用起来了，欢迎点亮右上角 **⭐ Star**，也欢迎微信扫码关注微信公众号 **「算力白肉」**——持续分享 **AI Agent 实战工作流、低成本开源算力压榨技巧、个人自动化工具与商业落地复盘**！
>
> <p align="center">
>   <img src="./assets/wechat_qr.jpg" width="200" alt="算力白肉 微信公众号二维码" />
>   <br />
>   <sub>微信扫码或搜索 <b>「算力白肉」</b> ｜ 一起把硬核算力讲出烟火气</sub>
> </p>
