# 开源数字人干播全链路：模型架构、多场景配置、显卡实测与商用合规指南

> 本文档为 `colab-avatar-studio` 的深度技术与选型参考。所有模型仓库 ID、协议与 CUDA/显存表现均经公开文档或 Google Colab 实机验证（实测口径：`2026-12`）。

---

## 一、端到端干播架构（本机零算力 + 单台热机三环境隔离）

```mermaid
flowchart LR
    subgraph Local["💻 本机 (macOS / Windows / Linux · 零 GPU 计算)"]
        V["01_voices/<br/>10-15s 原声 + 原文"]
        A["02_avatars/<br/>正面定妆照 / 复用底片"]
        S["03_scripts/<br/>口播文案 (≤10分钟)"]
        O["04_outputs/<br/>成品 MP4 + 克隆音频"]
        C["05_tmp_chunks/<br/>60s 断点续跑缓存"]
    end

    subgraph Colab["☁️ Google Colab 单台热机 (L4 / A100)"]
        E1["venv_wan22 (Py3.13)<br/>Wan2.2-TI2V-5B / I2V-A14B<br/>Apache 2.0"]
        E2["venv_cosyvoice3 (Py3.13)<br/>Fun-CosyVoice 3-0.5B<br/>Apache 2.0"]
        E3["musetalk_venv (Py3.10)<br/>MuseTalk 1.5 + faster-whisper<br/>MIT"]
    end

    A -->|上传定妆照| E1
    E1 -->|Ping-Pong 25fps 动态底片| A
    V & S -->|上传原声+文案| E2
    E2 -->|整稿音频 WAV| O
    A & O -->|上传底片+音频| E3
    E3 -->|每60s切片回传| C
    E3 -->|NVENC/x264 合并成片| O
```

**为什么必须三虚拟环境隔离？**
* `Wan2.2` 需要最新 `diffusers>=0.35.0` + `transformers>=4.49.0`；
* `Fun-CosyVoice 3` 必须锁定 **`transformers==4.51.3`**（`5.x` 会破坏 Qwen2 `past_key_values` 导致吐字乱码），且需与同版 `torchaudio` 对齐；
* `MuseTalk 1.5` 依赖 OpenMMLab（`mmcv==2.0.1` / `mmdet==3.1.0` / `mmpose==1.1.0`），需独立 **Python 3.10 + `torch==2.0.1+cu118` + `transformers==4.39.2` + `huggingface_hub==0.30.2`**。
* 通过在同台云端热机内构建 3 个独立 `uv` 虚拟环境，三者零冲突、单台机器连续复用，无需反复关机重新排队抢卡。

---

## 二、不同视频制作场景的推荐模型配置（UP 主选型速查）

| 制作场景 | 动态/形象层 | 语音克隆层 | 口型/渲染层 | 推荐 GPU | 商用协议评级 | 适用人群与特点 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **方案 A：日常干播性价比标配（本 Skill 默认）** | `Wan-AI/Wan2.2-TI2V-5B-Diffusers`（动态底片一次生成永久复用） | `FunAudioLLM/Fun-CosyVoice3-0.5B-2512`（普通话/18+方言/9外语） | `TMElyralab/MuseTalk` v1.5（60s 切片续跑）+ `faster-whisper` | **`L4`** (22.5G) / **`A100`** (40G/80G) | 🟢 **全绿灯**<br/>Apache 2.0 + MIT | 90% 知识/科技/口播 UP 主主力，支持最长 10 分钟长干播，单条成本极低 |
| **方案 B：真人实拍极速复用线（最强真实感）** | 手机架稳实拍 **30 秒自然呼吸/轻点头视频**（直接放 `02_avatars/`，跳过 Wan2.2） | `Fun-CosyVoice 3-0.5B` | `MuseTalk` v1.5 | **`L4`** / **`A100`** | 🟢 **全绿灯**<br/>Apache 2.0 + MIT | 状态好时实拍一次，以后每期换稿直接出片；画质与肢体 100% 真人感，省去底片算力 |
| **方案 C：旗舰电影感底片线（高光爆款）** | `Wan-AI/Wan2.2-I2V-A14B-Diffusers`（双阶段 MoE 14B 满血） | `Fun-CosyVoice 3-0.5B` | `MuseTalk` v1.5（在 A100 跑）或 `LatentSync`（见合规说明） | **`A100-80G`**（三步通吃）或 **`G4-96G`**（独立造底片） | 🟢 全绿灯（若换 LatentSync 为 🟡） | 追求极致皮肤纹理、光影质感与更自然微动作的频道封面/重磅期 |
| **方案 D：端到端音频直驱大幅手势（短片进阶）** | `Wan-AI/Wan2.2-S2V-14B` 或 `antgroup/echomimic_v3`（音画联合直出） | `Fun-CosyVoice 3-0.5B` | 模型原生直出（无需二次贴嘴） | **`A100-80G`** / **`G4-96G`** | 🟢 **全绿灯**<br/>Apache 2.0 | 适合 15–60 秒高表现力开场/带货短片；长视频算力开销远高于方案 A |
| **方案 E：出海多语种 / 方言矩阵** | 复用方案 A/B 同一张底片 | `Fun-CosyVoice 3-0.5B`（`--style english / japanese / cantonese / sichuan / shanghai`） | `MuseTalk` v1.5 + `faster-whisper`（`--subtitle-lang en/ja/zh`） | **`L4`** / **`A100`** | 🟢 **全绿灯**<br/>Apache 2.0 + MIT | 一份文案多语种同声线分发（YouTube / B站 / 视频号 / TikTok） |

---

## 三、开源商用红绿灯（严查协议，避免 UP 主接商单踩雷）

> 评级标准：🟢 **Apache 2.0 / MIT**（代码与权重均可无条件商用）｜🟡 **OpenRAIL / 阈值商业条款 / 混合组件**（商用前需核对具体条款或替换依赖）｜🔴 **CC-BY-NC / Research Only**（严禁用于商业变现自媒体）。

| 环节 | 模型 / 仓库 | 代码协议 | 权重协议 | 商用评级 | 关键备注 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **动态底片** | `Wan-AI/Wan2.2-TI2V-5B-Diffusers` | Apache 2.0 | Apache 2.0 | 🟢 **首选** | L4/A100 稳跑 704×1280，本 Skill 默认主模 |
| **动态底片** | `Wan-AI/Wan2.2-I2V-A14B-Diffusers` | Apache 2.0 | Apache 2.0 | 🟢 **推荐** | 14B MoE 满血画质，建议 A100-80G / G4-96G |
| **音频直驱** | `Wan-AI/Wan2.2-S2V-14B` | Apache 2.0 | Apache 2.0 | 🟢 **推荐** | 端到端语音驱动视频，适合短片 |
| **音频直驱** | `antgroup/echomimic_v3` | Apache 2.0 | Apache 2.0 | 🟢 **推荐** | 蚂蚁开源音频驱动半身/手势数字人 |
| **声音克隆** | `FunAudioLLM/Fun-CosyVoice3-0.5B-2512` | Apache 2.0 | Apache 2.0 | 🟢 **首选** | 普通话 + 18+ 方言 + 9 外语，本 Skill 默认主模 |
| **声音克隆** | `index-tts/index-tts` (IndexTTS / 2) | Apache 2.0 | Bilibili Model License | 🟡 **注意条款** | 商用含月活/营收阈值条款（超 1 亿 MAU 或 1 亿年营收需书面授权），商用前请复核官方 LICENSE |
| **声音克隆** | `SWivid/F5-TTS` | MIT | **CC-BY-NC 4.0** | 🔴 **避坑** | 代码 MIT 但官方预训练权重与数据集为非商用协议，切勿直接商单裸用 |
| **声音克隆** | `2noise/ChatTTS` | **AGPL-3.0** | **CC-BY-NC 4.0** | 🔴 **避坑** | 强传染协议 + 权重严格限科研教育非商用 |
| **对口型** | `TMElyralab/MuseTalk` (v1.5) | MIT | MIT | 🟢 **首选** | 单步潜空间极速渲染，长视频吞吐之王，本 Skill 默认主模 |
| **对口型** | `bytedance/LatentSync` | Apache 2.0 | OpenRAIL / 自定义约束 | 🟡 **注意条款** | 嘴部细节高，但速度较慢；商用前请核对具体版本 Hugging Face Model Card 权重约束 |
| **面部驱动** | `KwaiVGI/LivePortrait` | MIT | MIT（**捆绑 InsightFace 非商用**） | 🟡 **需去依赖** | 核心 MIT，但默认人脸裁切依赖 `InsightFace buffalo_l`（仅限非商用科研），商用必须替换为合规检测器 |
| **字幕识别** | `Systran/faster-whisper` (`large-v3-turbo`) | MIT | MIT | 🟢 **首选** | GPU `float16` 秒级精准断句压字幕 |

---

## 四、Google Colab 显卡选型、架构兼容与实测数据

> **架构铁律**：`L4 ↔ A100` 三步全链路**一行代码不用改**，仅切换 `--gpu L4` / `--gpu A100` 即可通吃；`G4`（Blackwell `sm_120`）前两步零修改，但第 3 步 `MuseTalk 1.5` 锁定了 `torch==2.0.1+cu118` + `mmcv==2.0.1` 预编译轮子，在 `sm_120` 上存在 CUDA 核函数兼容风险，因此单机全流程推荐在 **`L4` / `A100`** 之间无缝切换。

| 显卡 | 架构 / 显存 | 本 Skill 三步兼容 | 显存策略（脚本自动适配） | 实测 / 典型耗时与费用参考 | 最佳定位 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`L4`**（默认） | Ada (`sm_89`) / 22.5 GB | ✅ 100% 原生 | 自动 `model_cpu_offload` + `VAE tiling` | 低费率主力（约 1.5–2 CU/hr 量级），适合日常高频批量出片 | **90% UP 主日常性价比主力** |
| **`A100`** | Ampere (`sm_80`) / 40 GB 或 80 GB | ✅ 100% 原生 | 40G 自动 `cpu_offload + VAE tiling`；80G 自动全量常驻 CUDA | **2026-12-05 A100-40G 实测**（`9.59 CU/hr`）：首次建环境 + 完整 3分31秒成片总计 **`6.20 CU`**（其中 Wan2.2 底片 `0.80 CU`、CosyVoice3 配音 `0.79 CU`、MuseTalk 1.5 四切片渲染 `4.00 CU`） | **L4 遇 503 时零改代码无缝顶班 / 赶工提速** |
| **`G4`** | Blackwell (`sm_120`) / 96 GB | ⚠️ 前两步原生；MuseTalk 慎用 | 96G 全量常驻 CUDA，可直跑 14B 满血模型 | 适合独立运行 `Wan2.2-I2V-A14B` / `Wan2.2-S2V-14B` 生成顶级底片 | **独立跑 14B 旗舰底片（非全流程首选）** |
| **`T4`**（不推荐） | Turing (`sm_75`) / 15 GB | ❌ 本 Skill 拒绝静默降级 | 显存与算力无法舒适承载 Wan2.2-5B 720p | 仅适合极早期研究测试 | 本 Skill 严格禁用静默降级 |

---

## 五、三层解耦超时模型与 503 应对规范

为避免常见“盲等卡死 / 误杀长任务 / 吞掉真实报错”问题，`studio.py` 采用严格解耦的三层超时架构（对照 `google-colab-cli` 官方源码规范）：

1. **开机申请层（Provision Timeout）**：显式传入 `COLAB_CLI_REQUEST_TIMEOUT=45`、`COLAB_CLI_ASSIGN_RETRIES=2`、`COLAB_CLI_RETRY_BACKOFF=5`（内部最大重试预算 `150s`），外层守护 `180s` 严格大于内部预算，并实时流式打印日志，保证直接暴露 Google 真实状态码（如 `HTTP 503 Service Unavailable` = 机房临时无空卡，非代码故障，重试或 `L4 ↔ A100` 切换即可）。
2. **远端静默心跳层（`idle_timeout=300s`）**：同时透传 `colab exec --timeout 300` 并叠加跨平台本地守护线程监控 `last_output_ts`（5 分钟无任何输出即判定内核死锁，兼容新旧版本 `google-colab-cli` 与 Windows/macOS/Linux）。
3. **单步总时长上限（`wall_timeout`）**：与静默心跳完全分离（`Wan2.2: 3600s`、`CosyVoice 3: 1800s`、`MuseTalk 单切片: 1800s`），正常持续输出进度的长任务绝不会被误杀。

---

## 六、合规底线（商业创作者必读）

1. **肖像与声音授权**：仅使用创作者本人或已获明确书面授权的声音与形象素材。
2. **平台 AI 标注**：发布至 B 站、抖音、视频号、小红书、YouTube 等平台时，按平台规则勾选「内容由 AI 辅助生成」声明。
3. **协议核查**：若自行替换本 Skill 默认之外的第三方模型，发布商业广告前务必复核对应 Hugging Face / GitHub 仓库的 `LICENSE` 原文。
