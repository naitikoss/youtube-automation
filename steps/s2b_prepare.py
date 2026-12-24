"""Step 2b: prepare the approved script for scenes.
- splits off the riddle and answer (they must not be voiced)
- writes narration.md (spoken words only)
- writes story_bible.json, built part by part (a part is about 1.5 minutes):
    characters / backgrounds : one master entry each, the look never changes
    parts                    : which of them appear in each part"""
import csv, json, re
from datetime import date
from s1_topic import ROOT, ask_llm, read, latest_video
from s3_scenes import split, PART_WORDS
from voicebank import VOICE_TYPES

def get_parts(narration):
    parts, words = {}, 0
    for text in split(narration):
        parts.setdefault(words // PART_WORDS + 1, []).append(text)
        words += len(text.split())
    return {n: " ".join(t) for n, t in parts.items()}

def slug(name):
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")

def norm_voice(value):
    v = str(value or "").strip().lower().replace(" ", "_")
    return v if v in VOICE_TYPES else ""

def names_of(value):
    return [str(x) for x in value] if isinstance(value, list) and all(isinstance(x, str) for x in value) else []

def tidy(data, bible, text):
    """Accept small differences in the model's answer instead of failing."""
    if not isinstance(data, dict):
        raise ValueError("the answer is not a JSON object")
    new_c = data.get("new_characters")
    new_b = data.get("new_backgrounds")
    if not isinstance(new_c, list) and isinstance(data.get("characters"), list):
        new_c = [c for c in data["characters"] if isinstance(c, dict)]          # a different layout
    if not isinstance(new_b, list) and isinstance(data.get("backgrounds"), list):
        new_b = [b for b in data["backgrounds"] if isinstance(b, dict)]
    new_c = [c for c in (new_c or []) if isinstance(c, dict) and c.get("name")]
    new_b = [b for b in (new_b or []) if isinstance(b, dict) and b.get("name")]
    low = text.lower()
    in_c = names_of(data.get("characters_in_part")) or names_of(data.get("characters"))
    if not in_c:                                    # guess: the new ones plus known ones named in the text
        in_c = [c["name"] for c in new_c] + [n for n in bible["characters"] if n.replace("_", " ") in low]
    in_b = names_of(data.get("backgrounds_in_part")) or names_of(data.get("backgrounds"))
    if not in_b:
        in_b = [b["name"] for b in new_b] + [n for n in bible["backgrounds"] if n.replace("_", " ") in low]
    for c in new_c:
        c["name"] = slug(c["name"])
    for b in new_b:
        b["name"] = slug(b["name"])
    in_c, in_b = [slug(x) for x in in_c if slug(x)], [slug(x) for x in in_b if slug(x)]
    return {"style": data.get("style"), "new_characters": new_c, "new_backgrounds": new_b,
            "characters_in_part": in_c, "backgrounds_in_part": in_b}

def describe_missing(kind, names, text, bible):
    """A second, small question for names the model used but did not describe."""
    if kind == "characters":
        what = ('characters. For each give "name" (exactly as listed), "role", "voice" (exactly one of: '
                + ", ".join(VOICE_TYPES) + ') and a fixed "look" (age, face, hair, clothes with colors, one '
                'recognizable detail)')
    else:
        what = 'places. For each give "name" (exactly as listed) and a "look" (where, time of day, light, colors, two or three objects)'
    prompt = (f"From this narration, describe these {what}.\nArt style: {bible['style'] or 'storybook'}\n"
              f"Names: {json.dumps(names)}\n\nNarration:\n" + text +
              "\n\nReply with only a JSON array of objects, one for each name.")
    for attempt in range(2):
        try:
            reply = ask_llm(prompt, timeout=300)
            data = json.loads(reply[reply.index("["): reply.rindex("]") + 1])
            return {slug(d["name"]): d for d in data if isinstance(d, dict) and d.get("name")}
        except (ValueError, OSError, KeyError) as e:
            print("    problem:", e, "- retrying...")
    return {}

def ask_part(n, text, bible):
    prompt = "\n\n".join([
        read("prompts/bible_prompt.md"),
        "Lessons:\n" + read("memory/lessons.md"),
        "Art style so far: " + (bible["style"] or "not set yet"),
        "Already in the bible:\n" + json.dumps(
            {"characters": bible["characters"], "backgrounds": bible["backgrounds"]}, ensure_ascii=False),
        f"Narration of part {n}:\n{text}"])
    reply = ""
    for attempt in range(3):
        try:
            reply = ask_llm(prompt, timeout=300)
            return tidy(json.loads(reply[reply.index("{"): reply.rindex("}") + 1]), bible, text)
        except (ValueError, OSError) as e:
            print("  problem:", e, "- retrying...")
            print("  the model said:", repr(reply[:300]))
    raise SystemExit(f"The model did not return a usable bible for part {n}. Run this step again.")

def main():
    folder = latest_video("script.md")
    if not folder:
        return print("No approved script found. Run step 2 first.")

    raw = (folder / "script.md").read_text(encoding="utf-8-sig")
    narration, _, tail = raw.partition("=====")
    narration = narration.strip()
    (folder / "narration.md").write_text(narration, encoding="utf-8")
    riddle = tail.strip()
    if riddle:
        (folder / "riddle.md").write_text(riddle, encoding="utf-8")
        log = ROOT / "memory/riddles.csv"
        log.parent.mkdir(exist_ok=True)
        with log.open("a", encoding="utf-8", newline="") as f:
            csv.writer(f).writerow([folder.name, " ".join(riddle.split()), date.today()])
        print("Riddle and answer saved in riddle.md and memory/riddles.csv (not voiced).")
    else:
        print("No riddle found after the ===== line.")

    bible = {"style": "", "characters": {}, "backgrounds": {}, "parts": []}
    for n, text in get_parts(narration).items():
        print(f"\nPart {n}...")
        data = ask_part(n, text, bible)
        bible["style"] = bible["style"] or str(data.get("style") or "")
        for c in data.get("new_characters", []):
            if c.get("name") and c["name"] not in bible["characters"]:      # an existing look is never changed
                voice = str(c.get("voice", "")).strip().lower().replace(" ", "_")
                bible["characters"][c["name"]] = {"role": c.get("role", ""),
                                                  "voice": voice if voice in VOICE_TYPES else "",
                                                  "look": c.get("look", "")}
        for b in data.get("new_backgrounds", []):
            if b.get("name") and b["name"] not in bible["backgrounds"]:
                bible["backgrounds"][b["name"]] = {"look": b.get("look", "")}
        # names used in this part but never described, or described without a voice type: ask once more
        need_c = [c for c in dict.fromkeys(data["characters_in_part"])
                  if c not in bible["characters"] or not bible["characters"][c]["voice"]]
        if need_c:
            print("  describing:", ", ".join(need_c))
            got = describe_missing("characters", need_c, text, bible)
            for c in need_c:
                d = got.get(c, {})
                if c not in bible["characters"]:
                    bible["characters"][c] = {"role": d.get("role", ""), "voice": norm_voice(d.get("voice")),
                                              "look": d.get("look", "")}
                elif not bible["characters"][c]["voice"]:
                    bible["characters"][c]["voice"] = norm_voice(d.get("voice"))      # the look is never changed
        need_b = [b for b in dict.fromkeys(data["backgrounds_in_part"]) if b not in bible["backgrounds"]]
        if need_b:
            print("  describing places:", ", ".join(need_b))
            got = describe_missing("backgrounds", need_b, text, bible)
            for b in need_b:
                bible["backgrounds"][b] = {"look": got.get(b, {}).get("look", "")}
        for c, e in bible["characters"].items():
            if not e["voice"] and c in data["characters_in_part"]:
                print(f"  WARNING: no voice type for {c}. Edit story_bible.json (man, woman, boy, girl ...).")
        chars = [c for c in data["characters_in_part"] if c in bible["characters"]]
        places = [b for b in data["backgrounds_in_part"] if b in bible["backgrounds"]]
        bible["parts"].append({"part": n, "characters": chars, "backgrounds": places})
        print("  characters:", ", ".join(chars) or "-")
        print("  backgrounds:", ", ".join(places) or "-")

    (folder / "story_bible.json").write_text(json.dumps(bible, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nStyle:", bible["style"])
    print(f"Total: {len(bible['characters'])} characters, {len(bible['backgrounds'])} backgrounds.")
    print(f"Saved {folder / 'story_bible.json'}. Open it and fix anything you dislike before step 3.")

if __name__ == "__main__":
    main()