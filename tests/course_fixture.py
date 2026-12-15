"""Generate a small synthetic two-language course. Never contacts a model."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def clip(file, color, frequency, duration, fps=24):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "lavfi", "-i",
                    f"color=c={color}:s=320x180:d={duration}:r={fps}", "-f", "lavfi", "-i",
                    f"sine=frequency={frequency}:duration={duration}:sample_rate=48000",
                    "-c:a", "aac", "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p", str(file)],
                   check=True, timeout=30)


def fixture(root):
    root = Path(root)
    root.mkdir(exist_ok=True, parents=True)
    studio = root / "private"
    voiceover = studio / "04_outputs" / "speaker_demo_final.mp4"
    checkpoint = studio / "05_tmp_chunks" / "speaker_demo" / "pipeline-v1.json"
    voiceover.parent.mkdir(parents=True)
    checkpoint.parent.mkdir(parents=True)
    clip(voiceover, "teal", 440, 1, fps=30)
    checkpoint.write_text(json.dumps({"schema": 1, "video": {
        "output": hashlib.sha256(voiceover.read_bytes()).hexdigest()}}), encoding="utf-8")
    clip(root / "begin.mp4", "navy", 550, 2)
    clip(root / "go.mp4", "darkred", 660, 1.5)
    clip(root / "done.mp4", "green", 770, 1)
    lesson = {"schema": "avatar-course/1", "id": "demo", "title": "Orientation · 入门",
              "format": "landscape", "languages": ["zh-CN", "en"], "scenes": [
                  {"id": "welcome", "versions": {
                      "zh-CN": {"title": "先看示例", "caption": "第一段声音", "job": "speaker_demo"},
                      "en": {"title": "Preview", "caption": "First note", "clip": "begin.mp4"}}},
                  {"id": "practice", "versions": {
                      "zh-CN": {"title": "练习", "caption": "第二段声音", "clip": "go.mp4",
                                "cues": [[0, 500, "第二段"], [500, 1500, "注意节奏"]]},
                      "en": {"title": "Practice", "caption": "Second note", "clip": "done.mp4"}}}
              ]}
    file = root / "course.json"
    file.write_text(json.dumps(lesson, ensure_ascii=False, indent=2), encoding="utf-8")
    return file, studio


if __name__ == "__main__":
    path, studio = fixture(sys.argv[1])
    print("Generated tones and colour slates only. No voice or avatar inference.")
    print(path, studio)
