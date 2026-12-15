"""Review logic, offline CLI, and real FFmpeg edition handoff (COURSE_MEDIA_TEST=1)."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import course
from course_fixture import fixture, clip


class Sources(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.studio = self.home / "studio"
        self.file = self.home / "course.json"
        self.output = self.studio / "06_courses" / "demo"
        self.source = self.home / "test.mp4"
        self.source.write_bytes(b"sample-media")
        self.data = {"schema": "avatar-course/1", "id": "demo", "title": "private-heading",
                     "format": "portrait", "languages": ["zh-CN", "en"],
                     "scenes": [{"id": "one", "versions": {
                         "zh-CN": {"title": "开场", "caption": "你好", "clip": "test.mp4"},
                         "en": {"title": "Intro", "caption": "private-text", "clip": "test.mp4"}}}]}
        self.save()

    def save(self):
        self.file.write_text(json.dumps(self.data), encoding="utf-8")

    def run_cli(self, *options, ok=True, offline=False):
        env = dict(os.environ)
        if offline:
            env["PATH"] = ""
        result = subprocess.run([sys.executable, str(ROOT / "scripts/studio.py"),
                                 "--studio-dir", str(self.studio), "course", str(self.file), *options],
                                env=env, capture_output=True, text=True, timeout=120)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr


class CourseUnit(Sources):
    def test_scene_timecodes_aligned_without_cumulative_roundoff(self):
        parsed = course.parse(self.file, self.studio)
        scene = parsed["scenes"][0]
        scene["cells"]["zh-CN"]["frames"] = 25
        result = course.timeline([scene] * 16, "zh-CN")
        self.assertEqual(result["chapters"][-1]["end"], 16667)
        for i in range(15):
            self.assertEqual(result["chapters"][i]["end"], result["chapters"][i+1]["start"])
        self.assertEqual(course.clock(60210), "00:01:00.210")
        self.assertIn("&lt;ABC&gt; &amp;", course.vtt([{"text": "<ABC> &", "start": 0, "end": 1}]))

    def test_cues_must_fit_the_localized_version(self):
        for invalid in [[[-1, 3, "x"]], [[1, 1, "x"]], [[0, 20, "a"], [19, 21, "b"]], [[True, 3, "a"]]]:
            with self.assertRaises(ValueError):
                course.captions({"cues": invalid})
        row = course.parse(self.file, self.studio)["scenes"][0]
        version = row["cells"]["en"]
        version["frames"] = 24
        version["fields"]["cues"] = course.captions({"cues": [[0, 1001, "late"]]})
        with self.assertRaisesRegex(ValueError, "exceeds"):
            course.timeline([row], "en")

    def test_reject_incomplete_or_duplicate_language_and_path(self):
        baseline = deepcopy(self.data)
        for bad in [["en", "en"], ["en"], ["en", "xx/yy"]]:
            self.data["languages"] = bad
            self.save()
            self.assertRaises(ValueError, course.parse, self.file, self.studio)
        self.data = baseline
        self.data["scenes"].append(self.data["scenes"][0])
        self.save()
        self.assertRaises(ValueError, course.parse, self.file, self.studio)
        for clip_path in ["../test.mp4", "http://example.org/test.mov", "C:\\video.mp4", "/tmp/test.mp4"]:
            with self.assertRaises(ValueError):
                course.source_file({"clip": clip_path}, self.home, self.studio)
        self.file.write_text('{"id":"one","id":"another"}')
        self.assertRaises(ValueError, course.load, self.file)

    def test_revise_original_flags_translation_even_though_its_bytes_are_unchanged(self):
        parsed = course.parse(self.file, self.studio)
        cache = self.output / "cache"
        previous, state = course.review(parsed, {}, cache)
        self.assertEqual(previous["unique_encodes"], 1)
        parsed["scenes"][0]["cells"]["zh-CN"]["review"] = "new"
        diff, _ = course.review(parsed, state, cache)
        self.assertEqual(diff["review"], [{"cell": "one:zh-CN", "reason": "changed"},
                                          {"cell": "one:en", "reason": "source_changed_recheck_translation"}])

    def test_irrelevant_filename_change_does_not_invalidate_media(self):
        before = course.process(self.file, self.studio, None, False)
        self.source.rename(self.home / "other-name.mp4")
        for entry in self.data["scenes"][0]["versions"].values():
            entry["clip"] = "other-name.mp4"
        self.save()
        after = course.process(self.file, self.studio, None, False)
        self.assertEqual(before, after)


class CourseIntegration(Sources):
    def test_cli_is_read_only_by_default_and_expired_approvals_fail(self):
        plan = self.run_cli(offline=True)
        self.assertFalse(plan["would_contact_colab"])
        self.assertNotIn("private", json.dumps(plan))
        self.assertNotIn(str(self.home), json.dumps(plan))
        self.source.write_bytes(b"edited-media")
        self.assertIn("Review expired", self.run_cli("--approve", plan["review_digest"], ok=False, offline=True))
        self.assertFalse(self.studio.exists())

    def test_altered_existing_pipeline_job_never_enters_an_edition(self):
        version = self.data["scenes"][0]["versions"]["en"]
        del version["clip"]
        version["job"] = "job1"
        self.save()
        media = self.studio / "04_outputs" / "job1_final.mp4"
        media.parent.mkdir(parents=True)
        media.write_bytes(b"source")
        check = self.studio / "05_tmp_chunks" / "job1" / "pipeline-v1.json"
        check.parent.mkdir(parents=True)
        check.write_text(json.dumps({"schema": 1,
                                     "video": {"output": hashlib.sha256(b"source").hexdigest()}}))
        self.assertEqual(self.run_cli()["unique_encodes"], 2)
        media.write_bytes(b"tamper")
        self.assertIn("checkpoint", self.run_cli(ok=False))
        self.assertFalse(self.output.exists())

    def test_interrupted_packaging_does_not_publish_or_leave_an_active_lock(self):
        approved = self.run_cli()["review_digest"]
        with patch.object(course, "normalize", side_effect=RuntimeError("interruption")):
            self.assertRaises(RuntimeError, course.process, self.file, self.studio, approved, False)
        self.assertFalse((self.output / "current.json").exists())
        self.assertFalse((self.output / ".building").exists())
        self.assertFalse(list((self.output / "editions").iterdir()))


@unittest.skipUnless(os.environ.get("COURSE_MEDIA_TEST") == "1", "Set COURSE_MEDIA_TEST=1 for real FFmpeg")
class RealCourseCLI(Sources):
    def test_cli_revision_caption_change_recovery_and_verified_package(self):
        self.file, self.studio = fixture(self.home / "real")
        plan = self.run_cli("--dry-run")
        release = self.run_cli("--approve", plan["review_digest"])
        self.assertEqual(release["normalized"], 4)
        self.assertEqual((release["lesson_muxes"], release["editor_muxes"]), (2, 4))
        self.assertEqual(release["frames"], {"zh-CN": 60, "en": 72})
        edition = Path(release["root"])
        self.assertEqual(self.run_cli("--verify")["mode"], "verified")
        captions = (edition / "learner/zh-CN/captions.vtt").read_text(encoding="utf-8")
        self.assertIn("00:00:01.500 --> 00:00:02.500", captions)
        content = (edition / "learner/index.html").read_text(encoding="utf-8")
        self.assertNotIn("speaker_demo", content)
        self.assertNotIn(str(self.home), content)
        self.assertNotIn("_final.mp4", content)
        for lang in ["zh-CN", "en"]:
            handoff = edition / "editor" / lang
            listed = course.load(handoff / "finish.json")
            self.assertEqual(listed["schema"], "video-studio/finish@1")
            self.assertEqual([s["asset"] for s in listed["shots"]],
                             [course.signature(f) for f in sorted(handoff.glob("*.mp4"))])
            video = edition / "learner" / lang / "lesson.mp4"
            course.ff(["-i", str(video), "-f", "null", "-"])
        again = self.run_cli()
        self.assertTrue(again["current_matches"])
        self.assertEqual(again["unique_encodes"], 0)
        self.assertEqual(self.run_cli("--approve", again["review_digest"], offline=True)["mode"], "unchanged")
        data = course.load(self.file)
        data["scenes"][0]["versions"]["zh-CN"]["caption"] = "修订"
        course.write(self.file, data)
        changed = self.run_cli()
        self.assertEqual(changed["unique_encodes"], 0)
        self.assertEqual(len(changed["review"]), 2)
        updated = self.run_cli("--approve", changed["review_digest"])
        self.assertEqual(updated["normalized"], 0)
        self.assertEqual((updated["lesson_muxes"], updated["editor_muxes"]), (0, 0))
        self.assertEqual(updated["reused_scene_instances"], 4)
        self.assertNotEqual(updated["edition"], release["edition"])
        self.assertIn("第一段声音", captions)
        self.assertEqual((edition / "learner/zh-CN/captions.vtt").read_text(encoding="utf-8"), captions)
        replacement = self.file.parent / "replacement.mp4"
        clip(replacement, "purple", 880, 1.25)
        data["scenes"][1]["versions"]["en"]["clip"] = "replacement.mp4"
        course.write(self.file, data)
        patch_plan = self.run_cli()
        self.assertEqual(patch_plan["review"], [{"cell": "practice:en", "reason": "changed"}])
        self.assertEqual(patch_plan["unique_encodes"], 1)
        patched = self.run_cli("--approve", patch_plan["review_digest"])
        self.assertEqual(patched["normalized"], 1)
        self.assertEqual((patched["lesson_muxes"], patched["editor_muxes"]), (1, 1))
        self.assertEqual(patched["reused_scene_instances"], 3)
        self.assertEqual(patched["frames"], {"zh-CN": 60, "en": 78})
        self.assertEqual(self.run_cli("--verify")["mode"], "verified")
        last = Path(patched["root"])
        data["scenes"][1]["versions"]["en"]["cues"] = [[0, 5000, "too long"]]
        course.write(self.file, data)
        self.assertIn("exceeds", self.run_cli("--approve", self.run_cli()["review_digest"], ok=False))
        del data["scenes"][1]["versions"]["en"]["cues"]
        course.write(self.file, data)
        self.assertEqual(self.run_cli("--verify")["edition"], patched["edition"])
        (last / "learner/en/lesson.mp4").write_bytes(b"truncated")
        self.assertIn("changed", self.run_cli("--verify", ok=False))
        repaired = self.run_cli("--approve", self.run_cli()["review_digest"])
        self.assertEqual(repaired["normalized"], 0)
        self.assertEqual((repaired["lesson_muxes"], repaired["editor_muxes"]), (1, 0))
        self.assertNotEqual(repaired["edition"], patched["edition"])
        self.assertEqual(self.run_cli("--verify")["mode"], "verified")


if __name__ == "__main__":
    unittest.main(verbosity=2)
