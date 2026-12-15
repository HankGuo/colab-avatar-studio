#!/usr/bin/env python3
"""Unit tests for the pure helpers in scripts/studio.py and scripts/remote/*.py.

These scripts are the orchestrator of a Colab-backed digital-human pipeline:
they parse CLI output, split a script into TTS-sized chunks, and format SRT
timestamps. All of that logic is deterministic, so it is testable without a
Colab session, a GPU or any third-party package.

The `scripts/remote/*.py` files are launcher scripts: the heavy lifting runs
inside a worker template string that is written to the remote VM. The pure
helpers we care about (sentence splitting, SRT timecodes) live inside that
template, so they are extracted with `ast` and executed in isolation rather
than imported.

Run: python3 tests/test_studio.py
"""

from __future__ import annotations

import ast
import importlib.util
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
REMOTE_DIR = SCRIPTS_DIR / "remote"


def _load_module(name: str, path: Path):
    """Import a script by path without relying on it being on sys.path."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_worker_function(path: Path, func_name: str, extra_imports: str = ""):
    """Extract a function that lives inside a worker template string.

    The launcher scripts embed the real worker code in a triple-quoted string
    that gets written to the remote VM. We pull the function's source out of
    that string via AST and exec it on its own, so it can be tested without
    ffmpeg, torch or a GPU.
    """
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    template = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "def " in node.value:
            if func_name in node.value:
                template = node.value
                break
    if template is None:
        raise AssertionError(f"{func_name} not found in a template string in {path}")

    worker_tree = ast.parse(textwrap.dedent(template))
    func_node = None
    for node in worker_tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == func_name:
            func_node = node
            break
    if func_node is None:
        raise AssertionError(f"{func_name} not found in the parsed worker template of {path}")

    # Reconstruct the function with its own leading comments/docstring.
    lines = source.splitlines()
    seg = ast.get_source_segment(textwrap.dedent(template), func_node)
    if seg is None:
        seg = "\n".join(lines[func_node.lineno - 1 : func_node.end_lineno])
    namespace: dict = {"__name__": f"_worker_{func_name}"}
    if extra_imports:
        exec(extra_imports, namespace)  # noqa: S102 - fixed, literal import lines
    exec(seg, namespace)  # noqa: S102 - extracted from this repository's own source
    return namespace[func_name]


studio = _load_module("avatar_studio", SCRIPTS_DIR / "studio.py")
lipsync = _load_module("avatar_lipsync", REMOTE_DIR / "colab_lipsync_musetalk.py")
split_text_sentences = _load_worker_function(
    REMOTE_DIR / "colab_tts_cosyvoice3.py",
    "split_text_sentences",
    extra_imports="import re",
)
# format_srt_ts is a module-level function in the lipsync launcher.
format_srt_ts = lipsync.format_srt_ts


class TestParseUsage(unittest.TestCase):
    """parse_usage turns `colab usage` output into a numeric summary."""

    def test_parses_balance_rate_and_active_assignments(self) -> None:
        text = (
            "Current balance: 118.42 CU\n"
            "Usage rate: 9.59 CU/hr\n"
            "Active assignments: 2\n"
        )
        parsed = studio.parse_usage(text)
        self.assertAlmostEqual(parsed["balance_cu"], 118.42)
        self.assertAlmostEqual(parsed["rate_cu_per_hr"], 9.59)
        self.assertEqual(parsed["active_assignments"], 2)
        self.assertEqual(parsed["raw"], text.strip())

    def test_missing_fields_become_none_not_zero(self) -> None:
        # A missing balance must NOT become 0.0: the caller prints the burn
        # rate and a false 0 would read as "you have no credits left".
        parsed = studio.parse_usage("nothing useful here")
        self.assertIsNone(parsed["balance_cu"])
        self.assertIsNone(parsed["rate_cu_per_hr"])
        self.assertIsNone(parsed["active_assignments"])

    def test_parses_zero_balance_distinctly_from_missing(self) -> None:
        parsed = studio.parse_usage("Current balance: 0 CU")
        self.assertEqual(parsed["balance_cu"], 0.0)
        self.assertIsNotNone(parsed["balance_cu"])

    def test_parses_decimal_balance(self) -> None:
        parsed = studio.parse_usage("Current balance: 0.5")
        self.assertAlmostEqual(parsed["balance_cu"], 0.5)


class TestParseSessions(unittest.TestCase):
    """parse_sessions extracts warm-session names from `colab sessions`."""

    def test_returns_empty_for_no_active_sessions(self) -> None:
        self.assertEqual(studio.parse_sessions("No active sessions"), [])

    def test_parses_bracketed_session_names(self) -> None:
        text = "[av-l4] L4 GPU\n[av-a100] A100 GPU\n"
        self.assertEqual(studio.parse_sessions(text), ["av-l4", "av-a100"])

    def test_ignores_decoration_and_placeholders(self) -> None:
        # The CLI prints a header, separators and a "?" placeholder for a
        # session it cannot name. None of those are usable session names.
        text = "[colab] listing sessions\nSession ID  GPU\n---\n[?]\n[av-l4] L4\n"
        sessions = studio.parse_sessions(text)
        self.assertNotIn("?", sessions)
        self.assertNotIn("Session", sessions)
        self.assertNotIn("---", sessions)
        self.assertIn("av-l4", sessions)

    def test_returns_empty_for_blank_output(self) -> None:
        self.assertEqual(studio.parse_sessions(""), [])
        self.assertEqual(studio.parse_sessions("   \n  \n"), [])


class TestSplitTextSentences(unittest.TestCase):
    """split_text_sentences chunks a script so CosyVoice never cuts mid-clause."""

    def test_splits_on_chinese_sentence_punctuation(self) -> None:
        # Short sentences are packed into one chunk by design (each chunk is
        # one TTS call, and too many calls means audible seams), so force a
        # split by exceeding max_chars.
        chunks = split_text_sentences("今天聊聊数字人。先看环境。再看效果。", max_chars=8)
        self.assertGreater(len(chunks), 1)
        self.assertEqual("".join(chunks), "今天聊聊数字人。先看环境。再看效果。")

    def test_splits_on_ascii_sentence_punctuation(self) -> None:
        chunks = split_text_sentences("First point. Second point! Third?", max_chars=8)
        self.assertGreater(len(chunks), 1)
        # The sentence-ending punctuation stays with the sentence it ends and
        # the separator spaces are consumed by the split, so rejoining the
        # chunks reproduces the text without the spaces between sentences.
        self.assertEqual("".join(chunks), "First point. Second point!Third?")

    def test_splits_on_semicolon_too(self) -> None:
        chunks = split_text_sentences("甲；乙。", max_chars=3)
        self.assertGreater(len(chunks), 1)
        self.assertEqual("".join(chunks), "甲；乙。")

    def test_merges_short_sentences_into_one_chunk(self) -> None:
        # Short sentences are packed together rather than emitted one by one:
        # each chunk is a separate TTS call, and too many calls means audible
        # seams between them.
        chunks = split_text_sentences("好的。行。开始。", max_chars=75)
        self.assertEqual(chunks, ["好的。行。开始。"])

    def test_respects_max_chars_when_splitting_long_sentence(self) -> None:
        # A single sentence longer than max_chars must be split on commas.
        long_sentence = "这是一个非常长的句子，" * 10 + "结束。"
        chunks = split_text_sentences(long_sentence, max_chars=20)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 20 + 2)  # a trailing comma may push it over

    def test_normalises_crlf_line_endings(self) -> None:
        chunks = split_text_sentences("第一行。\r\n第二行。", max_chars=75)
        self.assertEqual(chunks, ["第一行。", "第二行。"])

    def test_returns_empty_list_for_blank_text(self) -> None:
        self.assertEqual(split_text_sentences(""), [])
        self.assertEqual(split_text_sentences("   \n\n  "), [])

    def test_does_not_lose_characters(self) -> None:
        # Splitting must be lossless: dropped text means the narrator never
        # says it.
        text = "第一句。第二句！第三句？"
        joined = "".join(split_text_sentences(text, max_chars=75))
        self.assertEqual(joined, text)


class TestFormatSrtTimestamp(unittest.TestCase):
    """format_srt_ts renders the SRT timecode the video pipeline burns in."""

    def test_formats_zero(self) -> None:
        self.assertEqual(format_srt_ts(0), "00:00:00,000")

    def test_formats_hours_minutes_seconds_and_milliseconds(self) -> None:
        self.assertEqual(format_srt_ts(3661.5), "01:01:01,500")

    def test_formats_sub_second_precision(self) -> None:
        self.assertEqual(format_srt_ts(1.234), "00:00:01,234")

    def test_pads_every_component(self) -> None:
        self.assertEqual(format_srt_ts(61.007), "00:01:01,007")

    def test_handles_large_hours(self) -> None:
        self.assertEqual(format_srt_ts(36000), "10:00:00,000")


class TestStudioDirsAndLedger(unittest.TestCase):
    """ensure_studio_dirs / record_job manage the local studio workspace."""

    def test_creates_the_expected_directory_layout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            studio_dir = Path(tmp) / "avatar-studio"
            studio.ensure_studio_dirs(studio_dir)
            for sub in ["01_voices", "02_avatars", "03_scripts", "04_outputs", "05_tmp_chunks"]:
                self.assertTrue((studio_dir / sub).is_dir(), f"missing {sub}")
            self.assertTrue((studio_dir / "studio.json").is_file())

    def test_ensure_studio_dirs_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            studio_dir = Path(tmp) / "avatar-studio"
            studio.ensure_studio_dirs(studio_dir)
            studio.ensure_studio_dirs(studio_dir)
            self.assertTrue((studio_dir / "studio.json").is_file())

    def test_record_job_appends_to_the_ledger(self) -> None:
        import json

        with tempfile.TemporaryDirectory() as tmp:
            studio_dir = Path(tmp) / "avatar-studio"
            studio.ensure_studio_dirs(studio_dir)
            studio.record_job(studio_dir, {"stage": "avatar", "id": "job-1"})
            studio.record_job(studio_dir, {"stage": "voice", "id": "job-2"})
            data = json.loads((studio_dir / "studio.json").read_text(encoding="utf-8"))
            self.assertEqual(len(data["jobs"]), 2)
            self.assertEqual(data["jobs"][0]["stage"], "avatar")
            self.assertEqual(data["jobs"][1]["stage"], "voice")

    def test_record_job_preserves_earlier_entries(self) -> None:
        # A job ledger is the audit trail of what was generated and at what
        # cost; recording a new job must never truncate the previous ones.
        import json

        with tempfile.TemporaryDirectory() as tmp:
            studio_dir = Path(tmp) / "avatar-studio"
            studio.ensure_studio_dirs(studio_dir)
            studio.record_job(studio_dir, {"stage": "avatar", "cu": 0.8})
            studio.record_job(studio_dir, {"stage": "video", "cu": 4.0})
            data = json.loads((studio_dir / "studio.json").read_text(encoding="utf-8"))
            self.assertEqual([j["cu"] for j in data["jobs"]], [0.8, 4.0])


class TestStudioConfiguration(unittest.TestCase):
    """The GPU allow-list and the session defaults are safety rails."""

    def test_allowed_gpus_exclude_t4(self) -> None:
        # T4 is excluded on purpose: the pipeline silently produces garbage
        # on T4, so it must never be selectable.
        self.assertIn("L4", studio.ALLOWED_GPUS)
        self.assertIn("A100", studio.ALLOWED_GPUS)
        self.assertNotIn("T4", studio.ALLOWED_GPUS)

    def test_default_gpu_is_l4(self) -> None:
        self.assertEqual(studio.DEFAULT_GPU, "L4")

    def test_resolve_default_studio_dir_honours_env_var(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "custom-studio"
            os.environ["AVATAR_STUDIO_DIR"] = str(target)
            try:
                resolved = studio.resolve_default_studio_dir()
                self.assertEqual(resolved, target.resolve())
            finally:
                del os.environ["AVATAR_STUDIO_DIR"]

    def test_motion_presets_are_non_empty_and_distinct(self) -> None:
        for name, prompt in studio.MOTION_PRESETS.items():
            self.assertTrue(prompt.strip(), f"motion preset {name} is empty")
        self.assertEqual(len(set(studio.MOTION_PRESETS.values())), len(studio.MOTION_PRESETS))

    def test_media_extension_sets_are_disjoint_where_it_matters(self) -> None:
        # An extension in two sets would make the "what kind of file is this"
        # dispatch ambiguous.
        self.assertFalse(studio.IMAGE_EXTS & studio.VIDEO_EXTS)
        self.assertFalse(studio.AUDIO_EXTS & studio.VIDEO_EXTS)
        self.assertFalse(studio.IMAGE_EXTS & studio.AUDIO_EXTS)


if __name__ == "__main__":
    from test_resume import Resume  # Include offline pipeline tests in the direct CI entry point.
    unittest.main(verbosity=2)
