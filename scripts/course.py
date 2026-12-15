"""Review and assemble short multilingual courses. Local files only; no GPU or network."""
from __future__ import annotations

import hashlib
import html
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
from typing import Any, Optional

FPS = 24
MAX_BYTES = 128 * 1024 * 1024
SIZES = {"landscape": (1280, 720), "portrait": (720, 1280), "square": (900, 900)}
PLAYER = Path(__file__).with_name("course_player")
# Bump after changing the normalization filters or intermediate codec.
ENCODE_PROFILE = "course-h264-pcm24-v1"


def require(ok: Any, message: str) -> None:
    if not ok:
        raise ValueError(message)


def digest(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def signature(file: Path) -> str:
    require(not file.is_symlink() and file.is_file() and file.stat().st_size,
            "Missing, linked or empty source or artifact.")
    state = hashlib.sha256()
    with file.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            state.update(block)
    return state.hexdigest()


def distinct(items: list) -> dict:
    value = dict(items)
    require(len(value) == len(items), "Duplicate key in JSON.")
    return value


def load(file: Path) -> dict:
    require(not file.is_symlink() and file.is_file() and file.stat().st_size <= 2 * 1024 * 1024,
            "Missing, linked or oversized JSON file.")
    try:
        value = json.loads(file.read_text(encoding="utf-8-sig"), object_pairs_hook=distinct)
    except RecursionError as exc:
        raise ValueError("JSON nested too deeply.") from exc
    require(isinstance(value, dict), "Expected a JSON object.")
    return value


def write(file: Path, value: Any) -> None:
    with tempfile.NamedTemporaryFile("w", dir=file.parent, encoding="utf-8", delete=False) as out:
        json.dump(value, out, ensure_ascii=False, indent=2)
        out.write("\n")
    os.replace(out.name, file)


def slug(value: str) -> str:
    require(isinstance(value, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", value)
            and not re.fullmatch("con|aux|nul|prn|com[1-9]|lpt[1-9]", value),
            "Use lowercase a-z, digits, '_' or '-' for course and scene IDs.")
    return value


def text(value: str, limit: int) -> str:
    require(isinstance(value, str) and value.strip() and
            len(value.encode("utf-16-le")) <= limit * 2 and not re.search(r"[\x00-\x1f]", value),
            f"Use a non-empty, single-line text of at most {limit} UTF-16 units.")
    return value.strip()


def source_file(data: dict, directory: Path, studio: Path) -> tuple[Path, str]:
    require(("clip" in data) != ("job" in data), "Specify exactly one of clip or job.")
    if "clip" in data:
        ref = data["clip"]
        require(isinstance(ref, str) and ref and not Path(ref).is_absolute()
                and not re.search(r"(^|/)\.\.(/|$)|[:\\\x00]", ref),
                "Clips must be relative files inside the manifest directory.")
        file = directory / ref
        require(file.resolve().is_relative_to(directory) and not file.is_symlink(),
                "Clip resolves outside the course directory.")
    else:
        job = data["job"]
        require(isinstance(job, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}", job),
                "Use a simple stable pipeline job ID for a scene.")
        file = studio / "04_outputs" / (job + "_final.mp4")
        require(file.resolve().is_relative_to(studio), "Invalid studio asset.")
    require(file.suffix.lower() in {".mov", ".mp4", ".webm"} and file.is_file()
            and file.stat().st_size <= MAX_BYTES, "Expected a local MP4, MOV or WebM up to 128 MiB.")
    sha = signature(file)
    if "job" in data:
        state = load(studio / "05_tmp_chunks" / data["job"] / "pipeline-v1.json")
        require(state.get("schema") == 1 and isinstance(state.get("video"), dict)
                and state["video"].get("output") == sha, "Pipeline checkpoint does not match this scene.")
    return file, sha


def captions(data: dict) -> list[dict]:
    if "cues" not in data:
        return []
    items = data["cues"]
    require(isinstance(items, list) and 1 <= len(items) <= 150, "Use 1–150 cues per scene.")
    result, last = [], 0
    for row in items:
        require(isinstance(row, list) and len(row) == 3 and type(row[0]) is type(row[1]) is int
                and last <= row[0] < row[1] <= 90000, "Use non-overlapping [start_ms,end_ms,text] cues.")
        result.append({"start": row[0], "end": row[1], "text": text(row[2], 160)})
        last = row[1]
    return result


def parse(manifest: Path, studio: Path) -> dict:
    data = load(manifest)
    require(data.get("schema") == "avatar-course/1", "Expected avatar-course/1.")
    require(set(data) == {"schema", "id", "title", "format", "languages", "scenes"}, "Unexpected course fields.")
    course_id = slug(data["id"])
    title = text(data["title"], 120)
    fmt = data["format"]
    require(isinstance(fmt, str) and fmt in SIZES, "Choose portrait, landscape or square.")
    langs = data["languages"]
    require(isinstance(langs, list) and 1 <= len(langs) <= 8 and
            all(isinstance(tag, str) and re.fullmatch(r"[a-z]{2}(-[A-Z]{2})?", tag) for tag in langs)
            and len(langs) == len(set(langs)), "Use 1–8 distinct language tags (zh-CN, en, etc.); source first.")
    rows = data["scenes"]
    require(isinstance(rows, list) and 1 <= len(rows) <= 16, "Use 1–16 scenes per lesson.")
    scenes = []
    used = set()
    for row in rows:
        require(isinstance(row, dict) and set(row) == {"id", "versions"}, "Expected scene id and versions.")
        sid = slug(row["id"])
        require(sid not in used, "Scene IDs must be unique.")
        used.add(sid)
        versions = row["versions"]
        require(isinstance(versions, dict) and set(versions.keys()) == set(langs),
                f"{sid}: provide every language; silent language fallback is not supported.")
        cells = {}
        for lang in langs:
            item = versions[lang]
            require(isinstance(item, dict) and not set(item).difference({"clip", "job", "title", "caption", "cues"}),
                    "Unexpected scene version fields.")
            file, sha = source_file(item, manifest.parent, studio)
            fields = {"title": text(item.get("title"), 80), "caption": text(item.get("caption"), 56),
                      "cues": captions(item)}
            cells[lang] = {"file": file, "sha": sha, "fields": fields,
                           "key": digest([ENCODE_PROFILE, sha, fmt]),
                           "review": digest([sha, fields])}
        scenes.append({"id": sid, "cells": cells})
    return {"id": course_id, "title": title, "format": fmt, "languages": langs, "scenes": scenes}


def inspect_cached(cache: Path, key: str) -> int:
    try:
        meta = load(cache / (key + ".json"))
        frames = meta.get("frames")
        if type(frames) is int and 1 <= frames <= 90 * FPS and meta.get("sha") == signature(cache / (key + ".mov")):
            return frames
    except (OSError, ValueError):
        pass
    return 0


def review(course: dict, current: dict, cache: Path) -> tuple[dict, dict]:
    old = current.get("cells", {})
    cells, changes, order = {}, [], []
    needed, hits = set(), set()
    source = course["languages"][0]
    for row in course["scenes"]:
        sid = row["id"]
        order.append(sid)
        original = row["cells"][source]["review"]
        for lang, item in row["cells"].items():
            name = sid + ":" + lang
            cells[name] = {"content": item["review"], "source": original, "source_lang": source}
            prior = old.get(name)
            if not prior:
                changes.append({"cell": name, "reason": "new"})
            elif prior != cells[name]:
                reason = "changed" if prior.get("content") != item["review"] else "source_changed_recheck_translation"
                changes.append({"cell": name, "reason": reason})
            key = item["key"]
            if key in needed:
                continue
            needed.add(key)
            if inspect_cached(cache, key):
                hits.add(key)
    player = {n: signature(PLAYER / n) for n in ("index.html", "player.css", "player.js")}
    state = {"cells": cells, "order": order, "languages": course["languages"],
             "layout": digest([course["format"], course["title"]]), "player": player, "profile": ENCODE_PROFILE}
    review_id = digest([course["id"], state])
    # Also bind the ticket to the publication this reviewer saw.
    plan = {"mode": "local-course-review", "would_contact_colab": False, "uploads": [],
            "course": course["id"], "source": source, "review": changes,
            "removed": sorted(set(old) - set(cells)), "sequence_changed": order != current.get("order"),
            "heading_or_format_changed": state["layout"] != current.get("layout"),
            "languages_changed": course["languages"] != current.get("languages"),
            "unique_encodes": len(needed - hits), "unique_cached": len(hits),
            "review_digest": digest([review_id, current.get("edition")]),
            "current_matches": current.get("review_id") == review_id}
    return plan, {**state, "review_id": review_id}


def ff(args: list, probe: bool = False) -> bytes:
    name = "ffprobe" if probe else "ffmpeg"
    options = ["-v", "error"] if probe else ["-v", "error", "-nostdin", "-xerror", "-n"]
    try:
        return subprocess.run([name, *options, *args], capture_output=True, timeout=30 if probe else 600,
                              check=True).stdout
    except FileNotFoundError as exc:
        raise RuntimeError(f"Install {name} on PATH for local course packaging.") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{name} timed out; the prior edition is unchanged.") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"{name} failed. Check your clips, disk space, libx264 and AAC support.") from exc


def input_args(file: Path) -> list[str]:
    with file.open("rb") as stream:
        head = stream.read(12)
    if head[4:8] == b"ftyp":
        fmt = "mov"
    elif head[:4] == b"\x1a\x45\xdf\xa3":
        fmt = "matroska"
    else:
        raise ValueError("Only MP4/MOV (ftyp) and WebM can be assembled.")
    return ["-protocol_whitelist", "file", "-f", fmt, "-i", str(file)]


def probe(file: Path) -> tuple[dict, dict, float]:
    tracks = json.loads(ff(["-show_entries",
                            "stream=codec_type,codec_name,width,height,nb_frames,sample_aspect_ratio,duration:format=duration",
                            "-of", "json", *input_args(file)], probe=True))
    streams = tracks.get("streams", [])
    v = next((s for s in streams if s["codec_type"] == "video"), None)
    a = next((s for s in streams if s["codec_type"] == "audio"), None)
    require(v and a, "Each course scene needs both picture and narration; silent fallback is not allowed.")
    duration = float(v.get("duration", tracks.get("format", {}).get("duration", "nan")))
    require(math.isfinite(duration) and 0 < duration <= 301, "Cannot determine a bounded scene duration.")
    return v, a, duration


def verify_media(file: Path, size: tuple, frames: int, codec: str) -> None:
    v, a, duration = probe(file)
    require((v.get("width"), v.get("height")) == size and v.get("codec_name") == "h264" and
            a.get("codec_name") == codec and int(v.get("nb_frames", "0")) == frames and
            abs(duration - frames/FPS) < .03 and abs(float(a.get("duration", "-1")) - frames/FPS) < .05,
            "Frame count or audio alignment failed verification.")


def normalize(item: dict, size: tuple, cache: Path) -> int:
    key = item["key"]
    width, height = size
    with tempfile.TemporaryDirectory(dir=cache) as scratch:
        src = Path(scratch) / "source"
        shutil.copyfile(item["file"], src)
        require(signature(src) == item["sha"], "Source bytes changed during review. Run the plan again.")
        v, a, duration = probe(src)
        frames = round(duration * FPS)
        require(0 < frames <= 90 * FPS and v.get("width") and v.get("height") and
                v["width"] * v["height"] <= 4096 * 2304 and v.get("sample_aspect_ratio") in {None, "1:1", "0:1", "N/A"},
                "Each source must be <=90s, up to 4K, square pixels.")
        require(abs(float(a.get("duration", duration)) - duration) < .25,
                "Source audio and video differ by at least 250 ms; review the export before packaging.")
        out = Path(scratch) / "norm.mov"
        vf = (f"setpts=PTS-STARTPTS,fps={FPS},scale={width}:{height}:force_original_aspect_ratio=decrease:"
              f"force_divisible_by=2,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,"
              f"tpad=stop_mode=clone:stop=1,trim=end_frame={frames},setpts=N/({FPS}*TB)")
        af = f"aresample=48000,aformat=channel_layouts=stereo,apad,atrim=end_sample={frames*2000},asetpts=N/SR/TB"
        ff(["-threads", "1", *input_args(src), "-map", "0:v:0", "-map", "0:a:0", "-vf", vf, "-af", af,
            "-map_metadata", "-1", "-map_chapters", "-1", "-c:v", "libx264", "-threads", "2",
            "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "19", "-r", str(FPS),
            "-video_track_timescale", "24000", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(out)])
        verify_media(out, size, frames, "pcm_s16le")
        meta = {"sha": signature(out), "frames": frames}
        os.replace(out, cache / (key + ".mov"))
        write(cache / (key + ".json"), meta)
    return frames


def mux(clips: list[Path], destination: Path, frames: int, size: tuple) -> None:
    # The only concat entries are generated cache basenames (hex). PCM avoids
    # accumulating encoder delay at every chapter boundary.
    require(all(c.parent == clips[0].parent and re.fullmatch(r"[0-9a-f]{64}\.mov", c.name)
                for c in clips), "Invalid cached clip.")
    cache = clips[0].parent
    with tempfile.TemporaryDirectory(dir=cache) as scratch:
        entries = Path(scratch) / "sequence.txt"
        entries.write_text("".join(f"file {c.name}\n" for c in clips), encoding="ascii")
        # ffconcat paths are resolved relative to the list, not the process CWD.
        for c in set(clips):
            try:
                os.link(c, entries.parent / c.name)
            except OSError:
                shutil.copyfile(c, entries.parent / c.name)
        ff(["-protocol_whitelist", "file", "-f", "concat", "-safe", "1", "-i", str(entries),
            "-map", "0:v:0", "-map", "0:a:0", "-map_metadata", "-1", "-map_chapters", "-1",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(destination)])
    verify_media(destination, size, frames, "aac")


def clock(ms: int) -> str:
    return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d}.{ms%1000:03d}"


def vtt(cues: list[dict]) -> str:
    result = ["WEBVTT", ""]
    for cue in cues:
        result += [f"{clock(cue['start'])} --> {clock(cue['end'])}", html.escape(cue["text"], quote=False), ""]
    return "\n".join(result) + "\n"


def timeline(scenes: list[dict], language: str) -> dict:
    chapters, subtitles = [], []
    cursor = 0
    for row in scenes:
        item = row["cells"][language]
        info = item["fields"]
        begin = round(cursor*1000/FPS)
        cursor += item["frames"]
        finish = round(cursor*1000/FPS)
        chapters.append({"start": begin, "end": finish, "text": info["title"]})
        if info["cues"]:
            for cue in info["cues"]:
                require(begin + cue["end"] <= finish, "Caption exceeds its scene. Check the localized clip timing.")
                subtitles.append({**cue, "start": begin + cue["start"], "end": begin + cue["end"]})
        else:
            subtitles.append({"start": begin, "end": finish, "text": info["caption"]})
    require(cursor <= FPS*300, "Limit each language to five minutes per lesson.")
    return {"language": language, "frames": cursor, "chapters": chapters, "subtitles": subtitles}


def player(root: Path, data: dict) -> None:
    for file in ["player.css", "player.js"]:
        shutil.copyfile(PLAYER / file, root / file)
    # Plain JSON embedded as inert data, not JavaScript or HTML user markup.
    packed = json.dumps(data, ensure_ascii=True).replace("<", "\\u003c").replace("&", "\\u0026")
    page = (PLAYER / "index.html").read_text(encoding="utf-8")
    (root / "index.html").write_text(page.replace("COURSE_DATA", packed), encoding="utf-8")


def inventory(root: Path) -> dict:
    require(root.is_dir() and not root.is_symlink(), "Edition unavailable.")
    result = {}
    for f in sorted(root.rglob("*")):
        require(not f.is_symlink(), "Links are not allowed inside course packages.")
        if f.is_file():
            result[f.relative_to(root).as_posix()] = signature(f)
    return result


def verify(root: Path, current: dict) -> None:
    edition = current.get("edition")
    require(isinstance(edition, str) and re.fullmatch(r"[a-f0-9]{24}", edition), "No valid current edition.")
    files = inventory(root / "editions" / edition)
    require(files and files == current.get("files"), "Edition files missing, added or changed.")


def render(course: dict, root: Path, cache: Path, state: dict, edition: Path, current: dict) -> dict:
    size = SIZES[course["format"]]
    learner, editor = edition / "learner", edition / "editor"
    learner.mkdir()
    editor.mkdir()
    encoded, reused = 0, 0
    tracks, normalized = [], {}
    state["mux"] = {}
    counts = {"lesson_muxes": 0, "editor_muxes": 0}

    def deliver(clips: list[Path], out: Path, length: int) -> None:
        # Preserve unchanged language masters byte-for-byte. A missing artifact
        # does not invalidate other intact outputs from the same edition.
        name = out.relative_to(edition).as_posix()
        key = digest(["mp4-v1", [normalized[c.stem]["sha"] for c in clips]])
        state["mux"][name] = key
        if current.get("mux", {}).get(name) == key:
            prior = root / "editions" / current["edition"] / name
            try:
                if (prior.resolve().is_relative_to(root / "editions" / current["edition"])
                        and signature(prior) == current["files"].get(name)):
                    shutil.copyfile(prior, out)
                    require(signature(out) == current["files"][name], "Edition changed during packaging.")
                    return
            except (OSError, ValueError):
                if out.exists():
                    out.unlink()
        mux(clips, out, length, size)
        counts["lesson_muxes" if name.startswith("learner/") else "editor_muxes"] += 1

    for language in course["languages"]:
        target = learner / language
        target.mkdir()
        handoff = editor / language
        handoff.mkdir()
        clips, shots = [], []
        for idx, row in enumerate(course["scenes"]):
            item = row["cells"][language]
            key = item["key"]
            frames = normalized[key]["frames"] if key in normalized else inspect_cached(cache, key)
            if not frames:
                frames = normalize(item, size, cache)
                encoded += 1
            else:
                reused += 1
            if key not in normalized:
                normalized[key] = load(cache / (key + ".json"))
            item["frames"] = frames
            clip = cache / (key + ".mov")
            clips.append(clip)
            external = handoff / f"scene-{idx+1:02d}.mp4"
            deliver([clip], external, frames)
            require(external.stat().st_size <= MAX_BYTES, "Scene exceeds 128 MiB; shorten the source before handoff.")
            shots.append({"asset": signature(external), "first": 0, "frames": frames, "fit": "fit",
                          "x": 50, "y": 50, "volume": 100, "caption": item["fields"]["caption"]})
        require(sum(p.stat().st_size for p in handoff.glob("*.mp4")) <= 480*1024*1024,
                "Editor handoff exceeds 480 MiB; split this lesson.")
        write(handoff / "finish.json", {"schema": "video-studio/finish@1", "format": course["format"],
                                         "shots": shots, "music": None})
        track = timeline(course["scenes"], language)
        deliver(clips, target / "lesson.mp4", track["frames"])
        (target / "captions.vtt").write_text(vtt(track["subtitles"]), encoding="utf-8")
        (target / "chapters.vtt").write_text(vtt(track["chapters"]), encoding="utf-8")
        tracks.append(track)
    player(learner, {"title": course["title"], "tracks": tracks})
    return {"normalized": encoded, "reused_scene_instances": reused, "assembled_languages": len(tracks), **counts,
            "frames": {t["language"]: t["frames"] for t in tracks}}


def process(manifest: Path, studio: Path, approve: Optional[str], check: bool) -> dict:
    course = parse(manifest, studio)
    root = studio / "06_courses" / course["id"]
    cache = root / "cache"
    editions = root / "editions"
    require(all(not p.is_symlink() for p in [root.parent, root, cache, editions, root / "current.json"]),
            "Use an unlinked local course output directory.")
    require(not manifest.is_relative_to(root) and
            all(not item["file"].resolve().is_relative_to(root) for row in course["scenes"]
                for item in row["cells"].values()), "Keep sources separate from this course output directory.")
    pointer = root / "current.json"
    current = load(pointer) if pointer.exists() else {}
    if current:
        require(isinstance(current.get("cells"), dict) and all(isinstance(c, dict) for c in current["cells"].values())
                and isinstance(current.get("edition"), str) and re.fullmatch(r"[a-f0-9]{24}", current["edition"])
                and isinstance(current.get("mux", {}), dict) and isinstance(current.get("files"), dict),
                "Malformed publication state.")
    plan, state = review(course, current, cache)
    if check:
        verify(root, current)
        require(plan["current_matches"], "Edition intact but inputs or player changed; review before using it.")
        return {"mode": "verified", "edition": current["edition"], "files": len(current["files"]),
                "would_contact_colab": False}
    if approve is None:
        return plan
    require(approve == plan["review_digest"], "Review expired or changed. Review the current plan before building.")
    if plan["current_matches"]:
        try:
            verify(root, current)
        except ValueError:
            pass  # damaged exports get a fresh directory; never overwrite the original
        else:
            return {"mode": "unchanged", "edition": current["edition"], "normalized": 0,
                    "would_contact_colab": False}
    root.mkdir(parents=True, exist_ok=True)
    lock = root / ".building"
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise RuntimeError("Build already in progress. Resolve stale .building only when no build is running.") from exc
    try:
        require((load(pointer) if pointer.exists() else {}) == current, "Another edition was published; review again.")
        cache.mkdir(exist_ok=True)
        editions.mkdir(exist_ok=True)
        identifier = secrets.token_hex(12)
        with tempfile.TemporaryDirectory(dir=editions) as staging:
            temporary = Path(staging) / "edition"
            temporary.mkdir()
            result = render(course, root, cache, state, temporary, current)
            fresh, _ = review(parse(manifest, studio), current, cache)
            require(fresh["review_digest"] == approve, "Source or player changed during packaging. Review again.")
            files = inventory(temporary)
            temporary.rename(editions / identifier)
        # A failed build or interruption may leave an unreferenced edition,
        # never a pointer to a partially assembled set of languages.
        write(pointer, {**state, "edition": identifier, "files": files})
        return {"mode": "built", "edition": identifier, "root": str(editions / identifier),
                "would_contact_colab": False, **result}
    finally:
        lock.rmdir()
