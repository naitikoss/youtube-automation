"""Step 5b: plan the sounds for the video. The whole story goes to the AI in one request.
Result: sound_plan.json (ambience for runs of scenes, short effects tied to a word).
Run with the normal Python. The sounds themselves are fetched by s5c_sound_fetch.py."""
import json, re
from s1_topic import ROOT, ask_llm, read

def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")[:40]

def number(value, low, high, default):
    try:
        return round(min(max(float(value), low), high), 2)
    except (TypeError, ValueError):
        return default

def words_of(text):
    return set(re.findall(r"[a-z0-9']+", str(text).lower().replace("’", "'")))

def tidy(data, scenes):
    """Keep only usable entries and fix small mistakes of the model."""
    if not isinstance(data, dict):
        raise ValueError("the answer is not a JSON object")
    words = {s["id"]: words_of(s["narration"]) for s in scenes}
    ambience, effects = [], []
    for a in data.get("ambience") or []:
        if not isinstance(a, dict):
            continue
        ids = []
        for x in a.get("scenes") or []:
            try:
                if int(x) in words:
                    ids.append(int(x))
            except (TypeError, ValueError):
                pass
        name, query = slug(a.get("name")), " ".join(str(a.get("query", "")).split())
        if name and query and ids:
            ambience.append({"name": name, "query": query, "scenes": sorted(set(ids)),
                             "volume": number(a.get("volume"), 0.03, 0.25, 0.12)})
    for e in data.get("effects") or []:
        if not isinstance(e, dict):
            continue
        try:
            scene = int(e.get("scene"))
        except (TypeError, ValueError):
            continue
        name, query = slug(e.get("name")), " ".join(str(e.get("query", "")).split())
        if scene not in words or not name or not query:
            continue
        cue = str(e.get("cue_word", "")).lower().strip()
        effects.append({"name": name, "query": query, "scene": scene,
                        "cue_word": cue if cue in words[scene] else "",     # an unknown word means: scene start
                        "volume": number(e.get("volume"), 0.15, 0.8, 0.4)})
    seen, kept = set(), []
    for e in effects:                                   # at most one effect per scene, and not too many
        if e["scene"] not in seen:
            seen.add(e["scene"])
            kept.append(e)
    return {"ambience": ambience, "effects": kept[: max(3, len(scenes) // 2)]}

def main():
    folders = sorted(p for p in (ROOT / "videos").iterdir()
                     if (p / "scenes.json").exists() and (p / "scenes.json").stat().st_size)
    if not folders:
        return print("No scenes.json found. Run step 3 first.")
    folder = folders[-1]
    out = folder / "sound_plan.json"
    print("Video:", folder.name)
    if out.exists() and out.stat().st_size:
        if input("sound_plan.json exists. Replace it? (y/n) ").strip().lower() != "y":
            return
    scenes = json.loads((folder / "scenes.json").read_text(encoding="utf-8-sig"))
    payload = [{"id": s["id"], "background": s.get("background", ""), "narration": s["narration"]} for s in scenes]
    prompt = "\n\n".join([read("prompts/sound_prompt.md"),
                          "Lessons:\n" + read("memory/lessons.md"),
                          "Scenes:\n" + json.dumps(payload, ensure_ascii=False)])
    reply, plan = "", None
    for attempt in range(3):
        try:
            reply = ask_llm(prompt, timeout=600)
            plan = tidy(json.loads(reply[reply.index("{"): reply.rindex("}") + 1]), scenes)
            break
        except (ValueError, OSError) as e:
            print("  problem:", e, "- retrying...")
            print("  the model said:", repr(reply[:300]))
    if plan is None:
        raise SystemExit("The model did not return a usable sound plan. Run this step again.")
    out.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {out}")
    print(f"{len(plan['ambience'])} ambience sounds, {len(plan['effects'])} effects")
    for a in plan["ambience"]:
        print(f"  ambience {a['name']:<18} '{a['query']}'  scenes {a['scenes'][0]}..{a['scenes'][-1]}")
    for e in plan["effects"]:
        print(f"  effect   {e['name']:<18} '{e['query']}'  scene {e['scene']}, word '{e['cue_word'] or '(start)'}'")

if __name__ == "__main__":
    main()