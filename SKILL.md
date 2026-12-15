---
name: colab-avatar-studio
description: 通用全开源 AI 数字人 / 口播对口型 / 声音克隆工作台 Agent Skill（本机零显卡 + Google AI Pro / Google Colab L4 & A100 单会话热复用托管），面向自媒体 UP 主与开发者的云端开源 HeyGen / D-ID 替代流水线。适用于 Mac / Windows / Linux 无独立显卡创作者，需逐项核对权重许可的开源栈（Wan2.2 通义万相 + Fun-CosyVoice 3 + MuseTalk 1.5 + faster-whisper），跨 Agent 兼容 Antigravity / Claude Code / Codex / Cursor / Windsurf / WorkBuddy / CodeBuddy。内置跨平台前置检查与自动装 google-colab-cli、原生录音机采集、强制文案/选题确认闸门、60s 切片断点续跑与人工确认关机。中文触发词：数字人、开源数字人、AI数字人、免费数字人、虚拟主播、口播自动化、HeyGen开源替代、无显卡做数字人、Mac做数字人、克隆声音、音色克隆、口播对口型、唇形同步、Google AI Pro Colab、造分身底片、查数字人衣橱、关 Colab。English triggers: open-source digital human, HeyGen alternative, D-ID alternative, AI avatar, talking head video generator, lip sync, zero-shot voice cloning, Google Colab L4 A100 avatar pipeline.
license: MIT
compatibility: Cross-platform (macOS, Windows, Linux). Requires Python 3.9+ locally (pure stdlib) and Google Colab L4+ (Google AI Pro, Colab Pro, or Pay-As-You-Go) via google-colab-cli.
metadata:
  author: HankGuo (算力白肉)
  version: "1.0.0"
  category: media-production
  tags: agent-skill, agent-skills, claude-code, claude-code-skill, codex-skill, ai-agent, digital-human, ai-avatar, talking-head, heygen-alternative, lip-sync, voice-cloning, google-colab, google-ai-pro, colab-cli, wan2-2, cosyvoice, musetalk, video-generation, open-source
---

# Skill: Colab Avatar Studio（通用 UP 主开源数字人干播工作台）

面向任意自媒体创作者 / UP 主的**通用、去绑定、使用前核对各组件许可**的开源数字人干播系统：

* **Skill 与个人资产彻底分离**：Skill 代码不含任何个人路径或账号信息；每位创作者的私有资产（原声、定妆照、循环底片、文案、成片）默认存放在工作区 `./avatar-studio` 或 `~/avatar-studio`（可用环境变量 `AVATAR_STUDIO_DIR` 或 `--studio-dir` 自由指定）。
* **云端生成**：本机负责管文件与发指令，全部推理与视频封装在 **Google Colab `L4` 起步（允许 `L4 / A100 / G4`，不静默降级 `T4`）** 上托管完成，无需 Google Drive。
* **默认模型（独立核对模型、权重和依赖许可）**：`Fun-CosyVoice 3`（Apache 2.0）+ `Wan2.2-TI2V-5B / I2V-A14B`（Apache 2.0）+ `MuseTalk 1.5`（MIT）+ `faster-whisper`（MIT）。
* **三大模型在同台热机上各自 `uv` 隔离零冲突**：`venv_wan22` / `venv_cosyvoice3` / `musetalk_venv`，支持单会话连续复用调试。

> **模型原理、显卡升级收益（`L4` vs `A100` vs `G4`）、发布前的授权检查及各环节更优替代方案，务必查阅**：`references/architecture-and-models.md`。

中控脚本：`<SKILL_DIR>/scripts/studio.py`（位于本 `SKILL.md` 同级的 `scripts/studio.py`；纯 Python 3 标准库，兼容 **Python 3.9–3.15**，零本机第三方依赖，**跨 macOS / Windows / Linux 通用**。执行命令前，Agent 应自动定位本 Skill 的安装路径 `<SKILL_DIR>`，例如 `~/.agents/skills/colab-avatar-studio` 或 `~/.claude/skills/colab-avatar-studio`；Windows 下将 `python3` 替换为 `python`）。

---

## 离线短课交付（独立于下方云端生成流程）

若用户已有合法授权的视频或已完成的 pipeline 任务，想要按章节维护多语种课程，使用 `studio.py course 清单.json`。它默认只读、无需账号或云端前置检查。原文变化时先向用户指出相关译版，不要自动替换、自动确认。由用户明确审阅授权后，才用 `--approve` 对应摘要进行本地 FFmpeg 打包，并用 `--verify` 复核。不得以打包为由上传原声或任务日志。仅将 learner 目录交给已授权收件人；editor 目录另作授权。详见 [course.md](references/course.md)。

## 核心铁律（任何 Agent 必须严格遵守）

试跑或复工优先用 `pipeline --job-id <代号> --resume --dry-run` 和本次真实输入参数；仅本地检查，无需先调用联网命令。确认素材的使用权、云端上传范围与费用后再移除 `--dry-run`。真实执行会把所需原声、文案、图片或视频等发送到 Colab。全缓存命中不会联系 Colab，也不会关闭已有会话。

1. **渐进式交互，绝不一次甩大表单**：启动时先跑 `doctor` + `inventory`，看清当前用户的资产目录与 Colab 状态，**缺哪一步才向用户要哪一项素材**。
2. **最低 `L4` 起步，绝不静默降级**：只允许 `L4 / A100 / G4`（其中 **`L4 ↔ A100` 三步全链路零改代码原生通吃**；`G4` Blackwell 架构仅推荐用于独立跑 `Wan2.2` / `CosyVoice 3`，第 3 步 `MuseTalk 1.5` 依赖 `cu118` 预编译轮子可能不兼容 `sm_120`）。遇 Google 机房临时 `503 Service Unavailable`（无空闲卡）时如实告知，由用户选择重试或切换 `A100`，绝不擅自降级为 `T4` 或静态图糊弄效果。
3. **单会话热复用 + 产出后人工确认关机**：
   * 开机后（默认会话 `av-l4`），`avatar` → `voice` → `video` → 调参重试**全程默认保持热机复用**，避免中途关机后抢不到卡和重复冷启动；
   * 每次产出完成后，向用户汇报成品路径、本次耗点、当前实时速率与剩余余额，并**明确询问：“产出已完成，还要继续微调或再跑一条吗？如果不用了，请告诉我马上关机停表。”**
   * 用户确认关机后，立刻执行 `studio.py stop-all` 并二次核验 `Active=0 | Rate=0.0/hr`。（若用户明确要求跑完自动停机，传 `--auto-stop`。）
4. **登录、换号、付款由人类亲自操作**：严禁绕过浏览器认证或代操支付。
5. **商用版权红线**：克隆声音与形象必须为创作者本人或获明确书面授权；严禁推荐非商用（CC-BY-NC / Research Only）权重用于商业自媒体。

---

## 完整 5 步干播工作流（每一环均可独立替换）

### 第 1 步：跨平台前置环境检查、自动安装与换账号（`bootstrap` / `doctor`）

首次使用或在任何新电脑（macOS / Windows / Linux）上启动时，**必须先跑前置环境检查**；若未安装 `google-colab-cli`，向用户确认后通过 `--install` 跨平台自动安装（有 `uv` 用 `uv tool install`，无 `uv` 自动降级 `pip install --user`）：

```bash
# 检查 Python / uv / google-colab-cli / Google 授权 / 算力余额 / 本地目录
python3 ~/.agents/skills/colab-avatar-studio/scripts/studio.py bootstrap

# 若缺少 google-colab-cli，一键跨平台安装（Windows 把 python3 换成 python）
python3 ~/.agents/skills/colab-avatar-studio/scripts/studio.py bootstrap --install

# 盘点本地已有素材
python3 ~/.agents/skills/colab-avatar-studio/scripts/studio.py inventory
```

* **未登录 Google 账号**：请用户在终端运行 `colab --auth=oauth2 sessions`，在浏览器中完成登录授权。
* **切换 Google 账号**：清除系统钥匙串/凭据管理器中旧的 `colab-cli` OAuth 凭证后重新执行 `colab --auth=oauth2 sessions`，或通过 `colab --config <path>` 隔离会话状态。
* **余额不足或无 `L4` 权限**：运行 `colab pay` 打开官方页，引导开通 Pay As You Go（`\$9.99`/100 点，90 天有效）或 Colab Pro（`\$9.99/月` 起，支持 L4）。

---

### 第 2 步：声音建档 & 克隆（可随时重录/存多套声音）

主模：**`FunAudioLLM/Fun-CosyVoice3-0.5B-2512`**（Apache 2.0，普通话 + 18+ 方言 + 9 种外语；云端自动轻度降噪与句末自然切句）。

1. **采集原声（优先调系统自带原生录音机，绝不静默盲录！）**：
   * **首选（跨平台原生体验）**：运行 `open-recorder`——macOS 自动拉起系统自带 **语音备忘录（Voice Memos）** 并打开 `01_voices/` 目录，Windows 自动拉起系统 **录音机（Sound Recorder）** 并打开 `01_voices/` 目录；用户录完试听满意后直接拖入 `01_voices/`（支持 `.m4a/.wav/.mp3`，同时把念的文字存为同名 `.txt`）：
     ```bash
     python3 ~/.agents/skills/colab-avatar-studio/scripts/studio.py open-recorder
     ```
   * **兜底（仅当系统无桌面录音机时）**：使用内置带**麦克风选择器 + 实时声波**的浏览器录音器 `studio.py record-ui --name creator_voice`。
2. **强制文案 / 选题确认闸门（绝不静默默认测试稿！）**：
   * 在生成任何克隆音频前，**必须先明确向用户确认本次要讲什么内容**，提供 3 种入口：
     1. 用户直接发送现成口播文案，或指定本地文档（`.txt / .md`）路径；
     2. 用户只给一个**选题 / 几句想法 / 参考文章** → Agent 先按期望时长（约 220–260 字/分钟）写成自然口语逐字稿，**等用户审稿确认后再入库到 `03_scripts/`**；
     3. 用户明确表示仅先做技术测试 → 才选用预置测试稿。
3. **生成克隆音频**（支持 `mandarin` / `sichuan` / `cantonese` / `shanghai` / `english` / `japanese` / `cross_lingual` 或自定义 `--instruct`）：
   ```bash
   python3 ~/.agents/skills/colab-avatar-studio/scripts/studio.py voice \
     --ref-audio <studio>/01_voices/creator_voice.wav \
     --script <studio>/03_scripts/ep01.txt \
     --style mandarin
   ```

---

### 第 3 步：定妆照 & 动态语境循环底片（可建多套“衣橱”）

主模（L4 默认）：**`Wan-AI/Wan2.2-TI2V-5B-Diffusers`**（Apache 2.0）；升级画质（A100/G4）：**`Wan-AI/Wan2.2-I2V-A14B-Diffusers`**（Apache 2.0）。

1. **定妆照（子步 3A，零算力）**：由主控 Agent 图像工具或创作者精修生成 **正常中景半身比例、纯静态背景、光线均匀、手不挡嘴** 的正面照，用户确认后存入 `02_avatars/`。
2. **生成自然呼吸/眨眼/姿态循环底片（子步 3B，L4+）**：
   * 内置 3 种 `--motion-preset` 动态语境：`calm`（沉稳科普）、`chatty`（默认，松弛聊天）、`expressive`（轻手势表达），也可传 `--prompt` 完全自定义姿态语境。
   ```bash
   # 默认 L4 跑 Wan2.2-TI2V-5B
   python3 ~/.agents/skills/colab-avatar-studio/scripts/studio.py avatar \
     --image <studio>/02_avatars/look_01.jpg \
     --orientation portrait \
     --motion-preset chatty \
     --output-name look_01_loop

   # 升级 G4/A100 跑 Wan2.2-I2V-A14B 14B 满血画质
   python3 ~/.agents/skills/colab-avatar-studio/scripts/studio.py avatar \
     --image <studio>/02_avatars/look_01.jpg \
     --model-id Wan-AI/Wan2.2-I2V-A14B-Diffusers \
     --gpu G4 \
     --motion-preset chatty \
     --output-name look_01_14b_loop
   ```
   *(若创作者愿意手机实拍 30 秒真人视频放入 `02_avatars/`，可直接跳过本步进第 4 步。)*

---

### 第 4 步：2A 切片对口型出片（支持单步 `video` 或全链路一键 `pipeline`）

主模：**`TMElyralab/MuseTalk` v1.5**（MIT，60 秒切片本地断点续跑 + 人脸坐标跨切片复用 + 可选 `faster-whisper` 字幕 + GPU `h264_nvenc` 硬编码，支持最长 10 分钟干播）。

* **方式 A：单步合成视频**（已有底片与音频）：
  ```bash
  python3 ~/.agents/skills/colab-avatar-studio/scripts/studio.py video \
    --avatar <studio>/02_avatars/look_01_loop.mp4 \
    --audio <studio>/04_outputs/tts_ep01.wav \
    --job-id ep01
  ```
  *(追加 `--subtitles --subtitle-lang zh` 自动压字幕；断连后传相同 `--job-id` 自动断点续跑。)*

* **方式 B：单台热机一键跑完全链路（`pipeline`）**：
  ```bash
  python3 ~/.agents/skills/colab-avatar-studio/scripts/studio.py pipeline \
    --avatar-image <studio>/02_avatars/look_01.jpg \
    --avatar-name look_01_loop \
    --motion-preset chatty \
    --ref-audio <studio>/01_voices/creator_voice.wav \
    --script <studio>/03_scripts/ep01.txt \
    --style mandarin \
    --gpu L4 \
    --job-id ep01
  ```
  *(若已有底片 `.mp4`，将 `--avatar-image` 替换为 `--avatar-video <studio>/02_avatars/look_01_loop.mp4` 即可跳过造底片直出成片。)*

---

### 第 5 步：人工验收与关机停表（管家命令）

* **提前占一台热机**：`python3 ~/.agents/skills/colab-avatar-studio/scripts/studio.py start --gpu L4`
* **查实时余额、速率与任务台账**：`python3 ~/.agents/skills/colab-avatar-studio/scripts/studio.py status`
* **验收完成 → 一键关机并核验归零 `0.0/hr`**：`python3 ~/.agents/skills/colab-avatar-studio/scripts/studio.py stop-all`
