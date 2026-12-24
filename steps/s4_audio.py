"""Step 4: write the voice script. It uses the script from step 2 (script.md, without the riddle answer).
The whole script goes to the AI in one request, so the delivery stays consistent.
Result: voice_script.json, one list of speaking segments per scene (speaker, words with tags, speed, gaps).
Run with the normal Python. The audio itself is made by s4b_audio.py."""
import difflib, json, re
from s1_topic import ROOT, ask_llm, read, latest_video
from s3_scenes import split
from voicebank import VOICE_TYPES as VOICE_TYPES_ALL, assign, candidates, load_cast, load_config, resolve, save_cast

TAGS = ["laugh", "chuckle", "sigh", "gasp", "groan", "sniff", "shush", "cough", "clear throat"]
BAD_TAG = re.compile(r"\[(?!(?:%s)\])[^\]]*\]" % "|".join(TAGS))
ANY_TAG = re.compile(r"\[[^\]]*\]")
EMOTIONS = ["calm", "tense", "scared", "sad", "excited", "amused", "stern"]
TIMEOUT = 600
unknown_speakers = {}                            # speakers the model named that are not in the bible
stripped = []                                    # unsupported tags the model used

def words(text):
    text = ANY_TAG.sub(" ", str(text)).replace("’", "'")
    return re.findall(r"[a-z0-9']+", text.lower())

def number(value, low, high, default):
    try:
        return min(max(float(value), low), high)
    except (TypeError, ValueError):
        return default

def clean(segments, speakers, narrators):
    """Fix small mistakes of the model. Returns None when the segments are unusable."""
    if not isinstance(segments, list):
        return None
    out = []
    for g in segments:
        if not isinstance(g, dict):
            return None
        raw = str(g.get("text", ""))
        stripped.extend(BAD_TAG.findall(raw))
        text = BAD_TAG.sub("", raw)
        for q in '"“”':
            text = text.replace(q, "")
        text = " ".join(text.split())
        if not words(text):
            continue
        who = str(g.get("speaker", "narrator")).strip().lower()
        if who not in speakers and who not in narrators:
            unknown_speakers[who] = unknown_speakers.get(who, 0) + 1
        who = "narrator" if who in narrators or who not in speakers else who
        emotion = g.get("emotion") if g.get("emotion") in EMOTIONS else "calm"
        out.append({"speaker": who, "text": text, "emotion": emotion,
                    "speed": round(number(g.get("speed"), 0.85, 1.1, 0.95), 2),
                    "gap_after": round(number(g.get("gap_after"), 0.05, 0.7, 0.3), 2)})
    return out or None

def show_diff(original, model):
    a, b = words(original), words(model)
    shown = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if op != "equal" and shown < 6:
            print(f"    script: {' '.join(a[i1:i2])!r}  ->  model: {' '.join(b[j1:j2])!r}")
            shown += 1

def report_voices(types, cfg, cast):
    print("\nVoices:")
    short = {}                                  # voice type -> characters without any clip
    for sp, vt in types.items():
        path, how = resolve(sp, vt, cfg, cast)
        print(f"  {sp:<16} {vt or '-':<10} -> {(path.name + ' (' + how + ')') if path else 'NO CLIP'}")
        if sp != "narrator" and how in ("narrator", "none"):
            if vt:
                short.setdefault(vt, []).append(sp)
            else:
                print(f"    no voice type known for {sp}: edit story_bible.json or run s2b_prepare.py again")
    narrator_missing = resolve("narrator", "narrator", cfg)[0] is None
    if narrator_missing:
        print("Clip needed: narrator.wav (the old storyteller)")
    for vt, names in short.items():
        have = len(candidates(vt)) if vt in VOICE_TYPES_ALL else 0
        print(f"Add more voices of type '{vt}' (for example {vt}_{have + 1}.wav) for: {', '.join(names)}")

def ask(scenes, bible_text, retry):
    prompt = "\n\n".join([
        read("prompts/audio_prompt.md"),
        "Lessons:\n" + read("memory/lessons.md"),
        "Story bible (speaker names):\n" + bible_text,
        ("Some scenes failed the check because their words changed. Keep every word exactly.\n\n" if retry else "")
        + "Scenes:\n" + json.dumps(scenes, ensure_ascii=False)])
    try:
        reply = ask_llm(prompt, timeout=TIMEOUT)
        data = json.loads(reply[reply.index("["): reply.rindex("]") + 1])
        return data if isinstance(data, list) else []
    except (ValueError, OSError) as e:
        print("  problem:", e)
        return []

def main():
    folder = latest_video("script.md")
    if not folder:
        return print("No script found. Run step 2 first.")
    out = folder / "voice_script.json"
    if out.exists() and out.stat().st_size:
        if input("voice_script.json exists. Replace it? (y/n) ").strip().lower() != "y":
            return

    # the script from step 2, without the riddle answer (it is never voiced)
    text = (folder / "script.md").read_text(encoding="utf-8-sig").partition("=====")[0].strip()
    scenes = [{"id": i, "narration": t} for i, t in enumerate(split(text), 1)]

    hints = {}                                    # planned emotions from step 3, only if the scenes match
    plan = folder / "scenes.json"
    if plan.exists() and plan.stat().st_size:
        planned = json.loads(plan.read_text(encoding="utf-8-sig"))
        if [p["narration"] for p in planned] == [s["narration"] for s in scenes]:
            hints = {p["id"]: p.get("emotion", "calm") for p in planned}
        else:
            print("Note: scenes.json does not match script.md, so planned emotions are not used.")
    for s in scenes:
        s["planned_emotion"] = hints.get(s["id"], "calm")

    bible_file = folder / "story_bible.json"
    chars = {}
    if bible_file.exists():
        b = json.loads(bible_file.read_text(encoding="utf-8-sig"))
        chars = b.get("characters", {}) if isinstance(b.get("characters"), dict) else {}
    if not chars:
        print("WARNING: no characters found in story_bible.json (missing or in the old format), "
              "so every line will use the narrator voice. Run s2b_prepare.py first.")
    speakers = {"narrator"} | set(chars)
    narrators = {"narrator"} | {n for n, c in chars.items()
                                if re.search(r"storyteller|narrator|teller", str(c.get("role", "")), re.I)}
    bible_text = json.dumps({n: c.get("role", "") for n, c in chars.items()}, ensure_ascii=False)

    done, pending, last = {}, {s["id"]: s for s in scenes}, {}
    for attempt in range(3):
        if not pending:
            break
        print(f"\nAsking the model about {len(pending)} scenes (try {attempt + 1}). Whole script in one request..."
              if attempt == 0 else f"\nRetrying {len(pending)} scenes...")
        for item in ask(list(pending.values()), bible_text, attempt > 0):
            try:
                sid = int(item["id"])
            except (KeyError, TypeError, ValueError):
                continue
            if sid not in pending:
                continue
            segs = clean(item.get("segments"), speakers, narrators)
            last[sid] = " ".join(g["text"] for g in segs) if segs else ""
            if segs and words(pending[sid]["narration"]) == words(" ".join(g["text"] for g in segs)):
                done[sid] = segs
                pending.pop(sid)

    for sid, s in pending.items():
        print(f"\nScene {sid} could not be matched. Changed words in the model's last answer:")
        if last.get(sid):
            show_diff(s["narration"], last[sid])
        else:
            print("    the model gave no usable answer for this scene")
    for sid, s in pending.items():                # never block the pipeline: plain narrator fallback
        done[sid] = [{"speaker": "narrator", "text": s["narration"], "emotion": s["planned_emotion"]
                      if s["planned_emotion"] in EMOTIONS else "calm", "speed": 0.95, "gap_after": 0.3}]
    for segs in done.values():
        for g in segs:
            g["voice"] = "narrator" if g["speaker"] == "narrator" else (chars.get(g["speaker"]) or {}).get("voice", "")
    result = [{"id": s["id"], "narration": s["narration"], "segments": done[s["id"]]} for s in scenes]
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    allseg = [g for r in result for g in r["segments"]]
    who = {}
    for g in allseg:
        who[g["speaker"]] = who.get(g["speaker"], 0) + 1
    tags = sum(len(re.findall(r"\[[^\]]*\]", g["text"])) for g in allseg)
    print(f"\nSaved {out}")
    print(f"{len(result)} scenes, {len(allseg)} segments, {tags} tags.")
    print("Segments per speaker:", ", ".join(f"{k} {v}" for k, v in sorted(who.items())))
    if unknown_speakers:
        names = ", ".join(f"{k} {v}" for k, v in sorted(unknown_speakers.items()))
        print(f"WARNING: the model named speakers that are not in story_bible.json ({names}). "
              "Their lines use the narrator voice. Run s2b_prepare.py again, or add them to the bible.")
    if stripped:
        shown = ", ".join(sorted(set(stripped))[:6])
        print(f"Removed {len(stripped)} tags the voice engine cannot speak, for example: {shown}")
    if tags < len(result) // 10:
        print("Note: very few tags. Add [sigh], [gasp], [chuckle] by hand in voice_script.json where they fit, "
              "or run this step again.")
    if pending:
        print(f"WARNING: scenes {sorted(pending)} are plain narrator text (the model kept changing the words).")
    types = {}                                    # speakers in order of first appearance
    for r in result:
        for g in r["segments"]:
            types.setdefault(g["speaker"], g["voice"])
    cfg = load_config()
    cast = assign(types, cfg, load_cast(folder))
    save_cast(folder, cast)
    report_voices(types, cfg, cast)

if __name__ == "__main__":
    main()