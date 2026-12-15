# Recovery model / 恢复语义

[Google Colab documents variable runtime limits and hardware availability](https://research.google.com/colaboratory/faq.html). Assume the VM can disappear. A cached chunk is useful only when its source video and audio still match. [MuseTalk](https://arxiv.org/abs/2410.10122) describes the synthesis model, not this scheduler or a speed guarantee.

| Change / 变化 | What the next pipeline run may reuse with a stable job ID and `--resume` |
|---|---|
| Identical plan and outputs | All three stages. No remote calls. A previously active VM is **not stopped**, even with `--auto-stop`. |
| New script, reference, sidecar or voice style | The avatar. Narration reruns; the final is rebuilt. |
| New portrait, motion or model | Narration. Avatar and final rerun. |
| Different crop shift or chunk length | Avatar and narration, not rendered chunks. |
| Subtitle-only change | Avatar, narration, matching chunks. Remote preparation and merge still run. |
| Missing, mismatching or old unverified cache | Rebuild affected work. A damaged intermediate chunk is irrelevant if a complete final already matches. |

**Storage.** SHA-256 checks use streamed file contents, worker source and effective settings. Checkpoint JSON in `05_tmp_chunks/<job-id>/` stores only hashes, schema and indices. Downloads are staged before replacing a destination. This does not authenticate files, decode media or pin changing upstream weights. Protect the whole studio, including scripts, media and the job ledger. For a fresh generation after an upstream change, use a new job ID. Job IDs and avatar names must be filename stems, not paths. Never share a session between parallel jobs: remote worker paths are reused.

**Validation.** Run `python3 tests/test_studio.py`. The CLI tests execute local planning with no Colab executable. The synthetic two-chunk integration test interrupts chunk two, then observes one new chunk on retry, zero remote stages on identical rerun and zero chunk renders when changing subtitles alone. No hosted GPU, real media generation, price estimate or account action is tested. A dry run checks file presence and content, not format support, quota, billing or consent.

**中文速查。** 同一任务、同一云会话不能并发；脚本或参考音变化重做声音，换照片重做底片，只改字幕仍要重新准备和合并。素材字节、相关参数、远程脚本或输出校验不符就重算。上游权重并未锁版本；需要完全重做时请使用新任务代号。核对旧会话是否仍在计费。测试只用本地合成数据模拟云服务，不证明真实成片质量、GPU 耗时或节省金额。
