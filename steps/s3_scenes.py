"""Step 3: split the narration into scenes.json. Python splits the text, so your words never change.
Every scene gets the full look of its characters and its background, so nothing has to be looked up later."""
import json, re
from s1_topic import ROOT, ask_llm, read, latest_video

SCENE_WORDS, PART_WORDS, BATCH = 25, 230, 15     # about 10 s per scene, 1.5 min per part
VOICE = {"calm": (0.4, 0.5), "tense": (0.6, 0.4), "scared": (0.75, 0.35),
         "sad": (0.55, 0.4), "excited": (0.7, 0.4)}   # exaggeration, cfg_weight

def split_paragraph(script):
    scenes, cur = [], []
    for s in re.split(r"(?<=[.!?…][\"”’])\s+|(?<=[.!?…])\s+", " ".join(script.split())):
        if cur and len(" ".join(cur + [s]).split()) > SCENE_WORDS:
            scenes.append(" ".join(cur))
            cur = []
        cur.append(s)
    return scenes + [" ".join(cur)] if cur else scenes

def split(script):
    """A blank line in the script is a hard boundary: a scene never crosses it."""
    scenes = []
    for para in re.split(r"\n\s*\n", script.strip()):
        if para.strip():
            scenes += split_paragraph(para)
    return scenes

def describe(batch, bible_text):
    prompt = "\n\n".join([
        read("prompts/scene_prompt.md"),
        "Lessons:\n" + read("memory/lessons.md"),
        "Story bible for this part (use these exact names):\n" + bible_text,
        "Scenes:\n" + json.dumps(batch, ensure_ascii=False),
        'Reply with only a JSON array, one object per scene, with keys "id", "emotion" (one of '
        + ", ".join(VOICE) + '), "pause_after" (seconds, 0.3 to 0.8), "characters" (list of short '
        'names), "background" (short name), "shot", "picture" (one sentence).'])
    for attempt in range(3):
        try:
            text = ask_llm(prompt)
            data = {int(x["id"]): x for x in json.loads(text[text.index("["): text.rindex("]") + 1])}
            if all(s["id"] in data for s in batch):
                return data
        except (ValueError, KeyError, TypeError, OSError) as e:
            print("  problem:", e)
        print("  retrying...")
    raise SystemExit("The model did not return usable scenes. Run this step again.")

def main():
    folder = latest_video("narration.md")
    if not folder:
        return print("No narration.md found. Run step 2b (s2b_prepare.py) first.")
    source = folder / "narration.md"
    if not source.exists():
        return print("Run step 2b first: it separates the riddle and builds the story bible.")
    bible_file = folder / "story_bible.json"
    bible = json.loads(bible_file.read_text(encoding="utf-8-sig")) if bible_file.exists() else {}
    if not isinstance(bible.get("characters"), dict) or "parts" not in bible:
        return print("story_bible.json is missing or in the old format. Run step 2b again.")
    out = folder / "scenes.json"
    if out.exists() and out.stat().st_size:
        if input("scenes.json exists. Replace it? (y/n) ").strip().lower() != "y":
            return

    scenes, words = [], 0
    for i, text in enumerate(split(source.read_text(encoding="utf-8-sig")), 1):
        scenes.append({"id": i, "part": words // PART_WORDS + 1, "narration": text})
        words += len(text.split())

    last_place = ""
    for entry in bible["parts"]:
        part = [s for s in scenes if s["part"] == entry["part"]]
        names, places = entry["characters"], entry["backgrounds"]
        text = json.dumps({"characters": {n: bible["characters"][n]["look"] for n in names},
                           "backgrounds": {p: bible["backgrounds"][p]["look"] for p in places}},
                          ensure_ascii=False)
        for start in range(0, len(part), BATCH):
            batch = part[start:start + BATCH]
            print(f"Part {entry['part']}: planning scenes {batch[0]['id']} to {batch[-1]['id']} of {len(scenes)}...")
            data = describe([{"id": s["id"], "narration": s["narration"]} for s in batch], text)
            for s in batch:
                d = data[s["id"]]
                emotion = d.get("emotion") if d.get("emotion") in VOICE else "calm"
                chars = [c for c in map(str, d.get("characters", [])) if c in bible["characters"]]
                place = d.get("background") if d.get("background") in bible["backgrounds"] \
                    else (last_place or (places[0] if places else ""))
                last_place = place
                s.update(emotion=emotion, exaggeration=VOICE[emotion][0], cfg_weight=VOICE[emotion][1],
                         pause_after=min(max(float(d.get("pause_after", 0.5)), 0.2), 0.8),
                         characters=chars, background=place, shot=d.get("shot", "medium"),
                         picture=d.get("picture", ""),
                         character_looks={c: bible["characters"][c]["look"] for c in chars},
                         background_look=bible["backgrounds"].get(place, {}).get("look", ""),
                         style=bible.get("style", ""))

    out.write_text(json.dumps(scenes, indent=2, ensure_ascii=False), encoding="utf-8")
    used_c = sorted({c for s in scenes for c in s["characters"]})
    used_b = sorted({s["background"] for s in scenes if s["background"]})
    print(f"\nSaved {len(scenes)} scenes to {out}")
    print("Characters to draw:", ", ".join(used_c))
    print("Backgrounds to draw:", ", ".join(used_b))

if __name__ == "__main__":
    main()