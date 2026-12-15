# Course editions · 多语言短课的改版与交付

**A local handoff, not a translation or voice model.** Start with authorized rendered files or completed `pipeline --job-id` outputs. Assemble up to 8 editions of the same lesson by stable chapter ID, with manually reviewed captions. Source changes flag other languages for review instead of silently replacing approved wording. No account or Colab call is needed for this workflow. The optional packaging step uses system FFmpeg and ffprobe (libx264 and AAC). The cloud `pipeline` is separate and may still incur fees.

**例子：英文课程只换了操作演示，中英文开场不变。** 改对应的文件即可。工具指出哪些章节需要重新复核，复用其余已验证的媒体。中文原片若有改变，英文版素材即便没动，也会收到「请重新核对译版」提示。交付面向培训团队和课程维护者，不是将同一个文案自动翻译成八种语言。

## Try an offline demonstration / 先用合成测试材料体验

Use a **new** empty folder. The demo makes four coloured slates and synthetic tones. One simulates an existing completed pipeline job, without invoking a model. No actual voice or face is included.

```sh
python3 tests/course_fixture.py avatar-studio/lesson-demo
python3 scripts/studio.py --studio-dir avatar-studio/lesson-demo/private course avatar-studio/lesson-demo/course.json
# Inspect the sources, captions and changed cells. Replace REVIEW_DIGEST with the printed review_digest.
python3 scripts/studio.py --studio-dir avatar-studio/lesson-demo/private course avatar-studio/lesson-demo/course.json --approve REVIEW_DIGEST
python3 scripts/studio.py --studio-dir avatar-studio/lesson-demo/private course avatar-studio/lesson-demo/course.json --verify
```

Open the resulting `root/learner/index.html` directly in a browser supporting H.264/AAC. Search chapter titles or caption text, jump to the matching cue and switch language. Language changes keep the **chapter and fractional position**, not an inferred word alignment. Native caption controls vary by browser. Final MP4s do not burn in new captions. Send the **whole learner folder** only to intended reviewers or learners, keeping its files together.

## 使用真实素材

准备一个单独目录，放入已授权、有声音和画面的短片与下面的 JSON。清单使用 UTF-8。先对照原片和人工译文确认口播、字幕、权利和公开范围。每个版本任选其一：

- `clip` 是相对清单目录的本地文件，不能是网址或越出目录。请用正斜杠分隔子目录。
- `job` 是同一个 `--studio-dir` 已完成的固定 pipeline 任务 ID，例如 `intro_zh`。工具从 `04_outputs` 读取成片，要求与 `05_tmp_chunks/<job>/pipeline-v1.json` 的视频哈希一致。它不会启动任务。要替换一个口播章节，先单独生成或重录那个章节，再改这一个文件或引用；整条长视频不会自动拆成语义章节。

```json
{
  "schema": "avatar-course/1",
  "id": "service-demo",
  "title": "设备上手 / First use",
  "format": "landscape",
  "languages": ["zh-CN", "en"],
  "scenes": [
    {
      "id": "welcome",
      "versions": {
        "zh-CN": {"title": "开机", "caption": "确认指示灯亮起", "job": "intro_zh"},
        "en": {"title": "Power on", "caption": "Check the indicator", "clip": "intro-en.mp4"}
      }
    },
    {
      "id": "check",
      "versions": {
        "zh-CN": {"title": "检查", "caption": "检查连接", "clip": "check-zh.mp4",
                  "cues": [[0, 1200, "打开面板"], [1300, 2500, "检查连接"]]},
        "en": {"title": "Check", "caption": "Check the connection", "clip": "check-en.mp4"}
      }
    }
  ]
}
```

- `languages` 第一项代表原始语言。示例格式：`zh-CN`、`en`。每一镜必须具备各语言版本，场景顺序以 `scenes` 为准。ID 只用小写英文字母、数字、下划线、短横线，以字母或数字开头，最多 48 字符。Job ID 可用英文字母、数字、下划线和短横线，最多 96 字符。
- `title` 用作已获准公开的章节名。`caption` 是**单行短字幕**，最多 56 个 UTF-16 单元，未指定 `cues` 时持续整章。可选 `cues` 是逐句人工字幕，每条为相对本语种当前章节的起止毫秒和单行文字，最多 150 条、每条 160 个 UTF-16 单元，不得重叠或超过章长。标题摘要不等于逐字稿；无障碍使用请准备完整、准确的对应字幕。
- 清单最大 2 MiB，单课 1–16 章、1–8 种语言。每章每语种 ≤90 秒、≤128 MiB，MP4/MOV (ftyp) 或 WebM，画面至多 4096×2304 像素总量，正方形像素；每种语言 ≤5 分钟，编辑包视频总计 ≤480 MiB。每个输入都要有音轨，但不会自动判断发音、口型、语言、静音或译文是否准确。请准备音画从头对齐、首音轨即讲解的常规 SDR 素材。
- 画幅 `landscape` 1280×720、`portrait` 720×1280、`square` 900×900。按比例补边、硬切、24 fps。首轮视频编码用本地 CPU，缓存 H.264 + 48 kHz PCM，避免逐章累加 AAC 编码延迟。每个交付 MP4 都使用 H.264 + AAC。文件本身已有的画面水印或硬字幕无法去除。

## Review, build, verify

1. `python3 scripts/studio.py course lesson.json` 等同 `--dry-run`。检查清单、文件字节和对应检查点，不创建课程目录、不调用 FFmpeg、不启动虚拟机。它不会探测时长、媒体支持或剩余磁盘。输出仅含 ID、变动和摘要；ID 本身不要用敏感内容。
2. 逐个核对 `review` 中的 `new`、`changed` 和 `source_changed_recheck_translation`，以及移除、换顺序、换画幅等变化。若译版需要重录，修改后先重新预览。不要让工作流自动把摘要回传当成人工同意。
3. 明确确认后，运行 `python3 scripts/studio.py course lesson.json --approve REVIEW_DIGEST`。摘要锁定当次内容、当前已发布版本、播放器和编码规则；内容变化则要求重新预览。它不是身份签名、版权证明或翻译质量认证。这里的「发布」仅指写入本机版本目录，不会联网发布。
4. 执行 `python3 scripts/studio.py course lesson.json --verify` 校验文件清单和 SHA-256，也检查当前课程是否已与输入不一致。它不代替人工审片，也不认证受信来源。如果工作目录非默认，**全部命令都在 course 之前加同一个 --studio-dir**。

| 变动 | 复用范围 |
| --- | --- |
| 完全相同且交付文件完好 | 直接复用，不需要 FFmpeg |
| 标题或字幕修改 | 复用完整视频和编辑片段，更新字幕、播放器数据及剪辑单 |
| 仅一条英语素材改动 | 仅重新编码该片段，重新封装其交接片段和英语整课；其余完整文件按校验结果复制 |
| 原语言变化 | 同章译文一并提示人工复核，不自动改译文，不凭空生成新音频 |
| 某个交付文件损坏 | 校验失败。确认后写全新版本，不覆盖损坏目录；未损坏且匹配的 MP4 可复用 |

`unique_encodes` 指按缓存估算的独立本机标准化工作量，并非云端生成或计费次数；完整交付复用时不必重建已丢失的中间缓存。实际用 `normalized`、`lesson_muxes`、`editor_muxes` 核对。旧版本和缓存会占用磁盘，预留足够空间。不允许并行打包同一课程。中断后先确认没有进程再检查 `.building` 锁。预览会重算哈希；构建时全部语言通过校验才切换 `current.json`。

### Which files go where?

- `06_courses/<id>/editions/<edition>/learner/`: offline player plus one MP4, captions WebVTT and chapter WebVTT per language. Only the learner materials belong here. Every included language, visible caption and scene is accessible. It is **not** SCORM, an LMS, DRM, a translator, access control or attendance tracking.
- `editor/<language>/`: the normalized chapter MP4s and `finish.json` for [Video Studio's finishing desk](https://github.com/HankGuo/video-studio/blob/release-readiness/2026-12-15/docs/delivery.md). Import this language’s clips in any order, then apply the recipe. It restores chapter order by hash, using the short `caption` for each chapter. Timed multi-cue captions stay in the learner WebVTT rather than transferring to a single-line editor. Share only with authorized editors.
- `cache/`, `current.json`, source materials, reference audio and job logs are private studio data, **not part of the learner handoff**. Restrict access to the whole studio. No verifiable consent or package signatures are created here.

## Why this shape / 对标和验证

- [Course author’s request and Articulate’s reply](https://community.articulate.com/discussions/discuss/update-to-the-content-of-training-courses-that-had-already-been-translated/1263582/replies/1264034): users reported that revising a module can disrupt previously approved translations. This is evidence of a workflow problem, not proof of willingness to pay.
- [Synthesia translation updates](https://help.synthesia.io/en/articles/14312285-how-do-i-update-translations-after-editing-a-video) and [HeyGen scene edits](https://help.heygen.com/en/articles/16007192-video-agent-faq) are relevant comparators. The local approach accepts files from multiple tools and lets owners keep immutable prior exports. It does not match their hosted collaboration or automatic translation.
- [Moodle video documentation](https://docs.moodle.org/405/en/Video) describes WebVTT captions and chapter tracks. Upload behavior in specific institutional LMS installations is untested.

```sh
COURSE_MEDIA_TEST=1 python3 -m unittest discover -s tests -v
# External Playwright and H.264/AAC-capable Chromium; PLAYWRIGHT_MODULE and CHROMIUM_PATH are optional.
node tests/course_browser.cjs
# Additional handoff to an existing checkout of the companion editor:
VIDEO_STUDIO_PATH=../video-studio node tests/course_browser.cjs
```

The synthetic two-chapter/two-language fixture requires four initial scene encodes. A caption correction requires zero new encodes or MP4 muxes. Replacing one English clip requires one new encode, one updated lesson mux and one editor mux. The test physically decodes media, checks chapter timing, interrupts a build, detects corrupt exports, and opens the offline page in Chromium. It does not run a hosted model, evaluate voice quality or prove revenue.
