"""Offline end-to-end CLI planning and integration with a synthetic I/O boundary, no Colab."""
import contextlib
import io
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
import studio


class Resume(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.output = self.home / "studio"
        self.media = self.home / "image.png"
        self.voice = self.home / "ref.wav"
        self.media.write_bytes(b"synthetic image")
        self.voice.write_bytes(b"synthetic ref")
        self.command = ["--studio-dir", str(self.output), "pipeline", "--avatar-image",
                        str(self.media), "--ref-audio", str(self.voice), "--job-id", "demo",
                        "--text", "private words", "--resume", "--auto-stop"]

    def cli(self, *flags):
        return subprocess.run([sys.executable, str(ROOT / "scripts/studio.py"), *self.command, *flags],
                              capture_output=True, text=True, timeout=15, env={**os.environ,"PATH":""})

    def test_cli_preflight_offline_no_writes_no_script_in_output(self):
        result = self.cli("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("private words", result.stdout)
        self.assertNotIn(str(self.home), result.stdout)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(json.loads(result.stdout)["stages"].values()), ["run"] * 3)
        for flags in [("--job-id", "../other"), ("--chunk-seconds", "0"), ("--text", "  ")]:
            self.assertEqual(self.cli(*flags).returncode, 1)
        self.assertFalse(self.output.exists())

    def test_direct_video_uses_no_portrait_or_prompt_and_rejects_conflicting_sources(self):
        self.command[self.command.index("--avatar-image")] = "--avatar-video"
        plan = self.cli("--dry-run")
        self.assertEqual(plan.returncode, 0, plan.stderr)
        self.assertEqual(json.loads(plan.stdout)["stages"]["avatar"], "provided")
        self.assertNotIn("portrait", plan.stdout)
        self.assertNotIn("motion prompt", plan.stdout)
        self.assertNotEqual(self.cli("--dry-run", "--avatar-image", str(self.media)).returncode, 0)
        self.assertFalse(self.output.exists())

    def test_same_size_and_timestamp_cannot_fool_cache(self):
        key = studio.file_signature(self.media)
        modified = self.media.stat().st_mtime_ns
        self.media.write_bytes(b"synthetic photo")
        os.utime(self.media, ns=(modified,modified))
        self.assertFalse(studio.matches_cache({"input":"id","output":key},"id",self.media))
        self.assertFalse(studio.matches_cache(None,"id",self.media))

    def test_atomic_partial_download_preserves_previous_output(self):
        def truncated(session, remote, target, auth):
            target.write_bytes(b"truncated")
            raise RuntimeError("disconnected")
        with patch.object(studio, "colab_download", side_effect=truncated):
            with self.assertRaises(RuntimeError):
                studio.download_atomic("session", "remote", self.media, None)
        self.assertEqual(self.media.read_bytes(), b"synthetic image")

    def fixture(self, *flags, fail_once=False):
        calls = []
        uploads = {}
        def upload(session, path, remote, auth):
            uploads[remote] = path.read_bytes()
        def execute(session, script, env, **kw):
            stage=env.get("MODE", "avatar" if "INPUT_IMAGE" in env else "voice")
            calls.append(stage)
            if stage=="render_chunk" and env["CHUNK_INDEX"]=="1" and fail_once:
                raise RuntimeError("connection interrupted")
        def download(session, remote, path, auth):
            payload = {
                "/content/av_job/manifest.json": b'{"total_chunks":2}',
                "/content/tts_output.wav": uploads.get("/content/tts_text.txt", b"none"),
                "/content/avatar_loop.mp4": self.media.read_bytes(),
            }.get(remote,b"f"*11000)
            path.write_bytes(payload)
        with patch.multiple(studio, ensure_warm_gpu_session=lambda *a,**k:None,
                            get_usage_safe=lambda **k:{}, report_billing=lambda **k:{},
                            print_warm_session_notice=lambda *a:None, colab_upload=upload,
                            colab_exec_script=execute, colab_download=download), \
                patch.object(studio, "stop_session_safe") as stop, contextlib.redirect_stdout(io.StringIO()):
            args=studio.build_parser().parse_args([*self.command,*flags])
            if fail_once:
                self.assertRaises(RuntimeError,args.func,args)
            else:
                self.assertEqual(args.func(args),0)
            self.assertEqual(stop.call_count,int(bool(calls)))
        return calls

    def test_recover_disconnect_full_reuse_and_subtitle_only(self):
        self.assertEqual(self.fixture(fail_once=True), ["avatar","voice","prepare","render_chunk","render_chunk"])
        self.assertEqual(self.fixture(), ["prepare","render_chunk","merge"])
        self.assertEqual(self.fixture(), [])
        plan=self.cli("--dry-run")
        self.assertFalse(json.loads(plan.stdout)["would_contact_colab"])
        self.assertEqual(self.cli().returncode,0)
        self.assertEqual(self.fixture("--subtitles"), ["prepare","merge"])
        self.assertEqual(self.fixture("--text", "new words"), ["voice","prepare","render_chunk","render_chunk","merge"])
        checkpoint=(self.output/"05_tmp_chunks"/"demo"/"pipeline-v1.json").read_text()
        self.assertNotIn("new words",checkpoint)
        self.assertNotIn(str(self.home),checkpoint)

    def test_corrupted_chunk_and_changed_geometry_rerender_only_affected_work(self):
        self.fixture()
        root=self.output/"05_tmp_chunks"/"demo"
        (root/"chunk_000.mp4").write_bytes(b"x"*11000)
        self.assertEqual(self.fixture("--subtitles"),["prepare","render_chunk","merge"])
        self.assertEqual(self.fixture("--bbox-shift","2"),["prepare","render_chunk","render_chunk","merge"])
        (root/"chunks-v1.json").write_bytes(b"broken")
        self.assertEqual(self.fixture("--bbox-shift","2","--subtitles"),["prepare","render_chunk","render_chunk","merge"])
        self.media.write_bytes(b"different portrait")
        self.assertEqual(self.fixture(),["avatar","prepare","render_chunk","render_chunk","merge"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
