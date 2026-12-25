"""Check a Flow job folder the way FlowPromptDesk's renderer (timeline.py) will, plus the job-level rules.

  python pipeline/check_job.py <job_folder> [--hook "chosen hook"] [--master prompts_src/master_prompt.md]

Exit code 0 = PASS (warnings allowed), 1 = FAIL. Mirrors the renderer's own checks so a job that passes here
loads and renders: anchors resolve exactly once, the timeline is contiguous to the frame, text is on screen
for at least 2 frames and inside the video, the end card is the final BLACK shot, SFX_BELL fires at the
start of that final shot (±1 frame), accents and the bed use approved IDs, and the cover moment lies inside
its shot. Job level: fewest batches (ceil(N/5), balanced, empty batches last), manifests, job_manifest,
Flow prompts and the Flow-safe word scan agree.
"""
import argparse, json, math, pathlib, re, sys, unicodedata

FPS = 30
BEDS = {"AMB_STONE", "AMB_WIND", "AMB_NIGHT"}
ACCENTS = {"SFX_CANDLE", "SFX_CLOTH", "SFX_FOOTSTEP", "SFX_PAGE", "SFX_CHAIN", "SFX_BELL", "SFX_BREATH"}
errors, warnings = [], []


def err(msg):
    errors.append(msg)


def tokens(text):
    return re.findall(r"\w+", unicodedata.normalize("NFKC", text).lower().replace("’", "'"))


def frame(s):
    return math.floor(s * FPS + .5)


def load(p):
    return json.loads(pathlib.Path(p).read_text("utf-8-sig"))


def check_edit(root, hook):
    spec = load(root / "edit_spec.json")
    al = load(root / "alignment.json")
    if spec.get("validation", {}).get("status") == "FAIL":
        err("edit_spec.json declares validation FAIL")
    pre = float(spec["timeline"]["pre_roll_sec"])
    audio = float(al["audio_duration_sec"])
    words = [(t, float(w["start"]), float(w["end"])) for w in al["words"] for t in tokens(w["text"])]
    flat = [w[0] for w in words]
    speech_start = float(al.get("speech_start_sec", words[0][1]))
    speech_end = float(al.get("speech_end_sec", words[-1][2]))
    glob_ = {"VIDEO_START": 0, "VO_AUDIO_START": pre, "VO_SPEECH_START": pre + speech_start,
             "VO_SPEECH_END": pre + speech_end, "VO_AUDIO_END": pre + audio}

    def res(ref, start=0, previous=0):
        k = ref["type"]
        if k == "FIXED_DURATION":
            return start + ref["seconds"]
        if k == "PREVIOUS_SHOT_END":
            return previous
        if k in glob_:
            return glob_[k]
        if k in ("VO_START", "VO_END"):
            err(f"deprecated timing type {k}")
            return previous
        ph = tokens(ref["phrase"])
        hits = [i for i in range(len(flat) - len(ph) + 1) if flat[i:i + len(ph)] == ph]
        if len(hits) != 1:
            err(f"anchor {k}|{ref['phrase']!r} matches {len(hits)} times (must be exactly 1)")
            return previous
        if k == "AFTER":
            return pre + words[hits[0] + len(ph) - 1][2]
        return pre + words[hits[0]][1]

    shots, prev = [], 0.0
    for s in spec["shots"]:
        a = res(s["start"], previous=prev)
        b = res(s["end"], start=a)
        if frame(a) != frame(prev):
            err(f"{s['id']}: gap or overlap after the previous shot ({a - prev:+.3f}s)")
        if frame(b) <= frame(a):
            err(f"{s['id']}: duration must be positive")
        if abs(b - a - s["target_duration_sec"]) > .08:
            warnings.append(f"{s['id']}: resolved {b - a:.3f}s vs target {s['target_duration_sec']:.3f}s")
        if s["source"] != "BLACK" and frame(b) - frame(a) > 8 * FPS:
            err(f"{s['id']}: generated shot longer than 8.000s")
        shots.append({**s, "a": a, "b": b})
        prev = b
    total = frame(prev)
    length = total / FPS
    if length < pre + audio - 1 / FPS:
        err("video ends before the narration audio")

    for e in spec["text_events"]:
        a = res(e["in"])
        b = res(e["out"], start=a)
        if not 0 <= frame(a) < frame(b) <= total:
            err(f"{e['id']}: text lies outside the video")
        elif frame(b) - frame(a) < 2:
            err(f"{e['id']}: text visible for fewer than two frames")
        if e.get("fallback") is not None and not isinstance(e["fallback"], str):
            err(f"{e['id']}: fallback must be null or a string")
    for e in spec["silence_events"]:
        a = res(e["start"])
        b = res(e["end"], start=a)
        if not 0 <= a < b <= length + 1 / FPS:
            err(f"{e['id']}: invalid silence interval")

    if spec["audio"]["bed"] not in BEDS:
        err(f"unknown bed {spec['audio']['bed']}")
    end_id = spec.get("end_card_shot_id")
    if end_id and not (end_id == shots[-1]["id"] and shots[-1]["source"] == "BLACK"):
        err("end_card_shot_id must be the final shot, and it must be BLACK")
    if len(spec["accent_events"]) > 3:
        err("more than 3 accent events")
    final_cut = shots[-1]["a"]
    for e in spec["accent_events"]:
        if e["sound"] not in ACCENTS:
            err(f"{e['id']}: unknown accent {e['sound']}")
            continue
        t = res(e["trigger"])
        if not 0 <= t < length:
            err(f"{e['id']}: accent outside the video")
        if e["sound"] == "SFX_BELL" and not (shots[-1]["source"] == "BLACK" and abs(t - frame(final_cut) / FPS) <= 1 / FPS):
            err(f"{e['id']}: SFX_BELL fires at {t:.3f}s, but the renderer requires the start of the final shot "
                f"({shots[-1]['id']}, {final_cut:.3f}s). Trigger it on the same anchor that starts the end card "
                f"(usually VO_AUDIO_END).")

    cover = spec["cover"]
    covered = [s for s in shots if s["source"] == cover["source"]]
    if not covered:
        err("cover source is not used in the timeline")
    else:
        m = res(cover["moment"]) if cover.get("moment") else (covered[0]["a"] + covered[0]["b"]) / 2
        if not any(frame(s["a"]) <= frame(m) < frame(s["b"]) for s in covered):
            err("cover moment is outside the cover shot")

    if hook is not None:
        t1 = next((e for e in spec["text_events"] if e["id"] == "TEXT_01"), None)
        if not t1 or " ".join(t1["content"].split()) != " ".join(hook.split()):
            err("TEXT_01 is not the chosen hook, verbatim")
    return [s["id"] for s in shots if s["source"] != "BLACK"]


def check_package(root, generated, master):
    ms = [load(p) for p in sorted((root / "manifests").glob("BATCH_*.json"))]
    if len(ms) != 4:
        err(f"expected 4 manifests, found {len(ms)}")
    counts = [len(m["shots"]) for m in ms]
    n = len(generated)
    used = math.ceil(n / 5) if n else 0
    want = [n // used + (1 if i < n % used else 0) for i in range(used)] + [0] * (len(ms) - used) if used else [0] * len(ms)
    if counts != want:
        msg = f"batch sizes {counts}, fewest-batches packing would be {want}"
        (warnings if sorted(counts, reverse=True) == want else errors).append(
            msg + (" (reuse groups may justify it: say so in the build plan)" if sorted(counts, reverse=True) == want else ""))
    in_manifests = []
    for m in ms:
        b = m["batch"]["batch_id"]
        if m["batch"]["video_generation_count"] != len(m["shots"]) or len(m["shots"]) > 5:
            err(f"{b}: video_generation_count / 5-shot limit")
        still_ids = {s["still_id"] for s in m["stills"]}
        for sh in m["shots"]:
            in_manifests.append(sh["shot_id"])
            if sh["source_still_id"] not in still_ids:
                err(f"{b}: {sh['shot_id']} uses a still not in this batch")
            if sh["output_filename"] != f"clips/{sh['shot_id']}.mp4":
                err(f"{b}: {sh['shot_id']} output_filename")
        if ("CHARACTER_SHEET" in m.get("assets", {})) != any(s.get("character_sheet_required") for s in m["stills"]):
            err(f"{b}: CHARACTER_SHEET asset must be present exactly when a still requires it")
    if sorted(in_manifests) != sorted(generated) or len(set(in_manifests)) != len(in_manifests):
        err("generated shots in edit_spec and manifests do not match one-to-one")
    jm = load(root / "job_manifest.json")
    if sorted(jm.get("expected_generated_clips", [])) != sorted(f"clips/{s}.mp4" for s in generated):
        err("job_manifest expected_generated_clips does not match the generated shots")
    if sorted(s for b in jm["flow"]["batches"] for s in b["expected_shots"]) != sorted(in_manifests):
        err("job_manifest expected_shots do not match the manifests")
    # Flow-safe scan
    flow = [s["image_prompt"] for m in ms for s in m["stills"]]
    flow += [x for m in ms for s in m["shots"] for x in (s["flow_motion_prompt"], s.get("flow_motion_prompt_fallback") or "")]
    flow += [p.read_text("utf-8") for p in sorted((root / "prompts").glob("BATCH_*.txt"))]
    if master and pathlib.Path(master).is_file():
        mp = pathlib.Path(master).read_text("utf-8")
        if "```\nfather geula," in mp:
            lst = mp.split("```\nfather geula,")[1].split("```")[0]
            terms = ["father geula"] + [t.strip() for t in lst.replace("\n", " ").split(",") if t.strip()]
            hits = sorted({t for x in flow for t in terms if re.search(r"\b" + re.escape(t) + r"\b", x, re.I)})
            if hits:
                err("Flow-safe scan hits: " + ", ".join(hits))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("--hook")
    ap.add_argument("--master", default=str(pathlib.Path(__file__).resolve().parent.parent / "prompts_src" / "master_prompt.md"))
    a = ap.parse_args()
    root = pathlib.Path(a.job)
    subs = [p for p in root.iterdir() if p.is_dir() and (p / "edit_spec.json").exists()] if not (root / "edit_spec.json").exists() else []
    if subs:
        root = subs[0]
    generated = check_edit(root, a.hook)
    check_package(root, generated, a.master)
    for w in warnings:
        print("WARN ", w)
    for e in errors:
        print("ERROR", e)
    print("PASS" if not errors else f"FAIL ({len(errors)} error(s))")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
