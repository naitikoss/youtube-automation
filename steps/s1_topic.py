"""Step 1: suggest video topics, let you pick one, create its folder."""
import csv, json, re, sys, urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_PROMPT = """Suggest story video ideas for a long-form YouTube video of 8 to 10 minutes
(16:9, storybook pictures with narration), in English. Each needs a strong opening, rising danger
and new twists, with few characters and places."""

def read(path):
    p = ROOT / path
    return p.read_text(encoding="utf-8-sig").strip() if p.exists() else ""

def latest_video(*needed):
    """The video folder to work on: the one you worked on last that has all the needed (non-empty) files.
    To work on another video, put  VIDEO=folder_name  in .env.  The empty placeholder 001_topic_name is ignored."""
    env = dict(l.strip().split("=", 1) for l in read(".env").splitlines() if "=" in l and not l.strip().startswith("#"))
    root = ROOT / "videos"
    if not root.exists():
        return None
    pinned = env.get("VIDEO", "").strip()
    if pinned:
        folder = root / pinned
        if all((folder / f).exists() and (folder / f).stat().st_size for f in needed):
            print(f"Video: {folder.name} (set by VIDEO in .env)")
            return folder
        print(f"Note: VIDEO={pinned} in .env does not have {', '.join(needed)}; looking for another video.")
    best = None
    for p in root.iterdir():
        if p.is_dir() and p.name != "001_topic_name" and all((p / f).exists() and (p / f).stat().st_size for f in needed):
            t = max((p / f).stat().st_mtime for f in needed)
            if best is None or t > best[0]:
                best = (t, p)
    if best:
        print("Video:", best[1].name)
    return best[1] if best else None

def ask_llm(prompt, timeout=180):
    env = dict(l.strip().split("=", 1) for l in read(".env").splitlines() if "=" in l)
    body = {"model": env["OMNIROUTE_MODEL"], "stream": False,
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(env["OMNIROUTE_URL"] + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + env["OMNIROUTE_KEY"]})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["choices"][0]["message"]["content"]

def get_ideas(note):
    log = ROOT / "memory/videos.csv"
    used = []
    if log.exists():
        with log.open(encoding="utf-8-sig", newline="") as f:
            used = [row[1] for row in csv.reader(f) if len(row) > 1]
    prompt = "\n\n".join([
        read("prompts/topic_prompt.md") or DEFAULT_PROMPT,
        "Lessons from earlier work:\n" + read("memory/lessons.md"),
        "Do not repeat these topics: " + "; ".join(used),
        "Extra request: " + note,
        'Reply with only a JSON array of 8 objects with the keys "title", "opening_line", "twist", "why_watch".'])
    text = ask_llm(prompt)
    return json.loads(text[text.index("["): text.rindex("]") + 1])

def save(idea):
    videos = ROOT / "videos"
    videos.mkdir(exist_ok=True)
    nums = [int(p.name[:3]) for p in videos.iterdir()
            if p.name[:3].isdigit() and p.name != "001_topic_name"]
    num = max(nums, default=0) + 1
    slug = re.sub(r"[^a-z0-9]+", "_", idea["title"].lower()).strip("_")[:40] or "video"
    folder = videos / f"{num:03d}_{slug}"
    for sub in ("audio", "images", "clips", "shorts", "output"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    (folder / "topic.md").write_text(
        "\n".join(f"{k}: {v}" for k, v in idea.items()), encoding="utf-8")
    (ROOT / "memory").mkdir(exist_ok=True)
    with (ROOT / "memory/videos.csv").open("a", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow([num, idea["title"], "topic chosen", date.today()])
    print("\nSaved:", folder)

def main():
    note = ""
    while True:
        print("\nThinking...")
        try:
            ideas = get_ideas(note)
        except (ValueError, OSError) as e:
            print("Could not get ideas:", e)
            if input("Try again? (y/n) ").strip().lower() == "y":
                continue
            return
        for i, x in enumerate(ideas, 1):
            print(f"\n{i}. {x['title']}\n   Opens: {x['opening_line']}\n   Twist: {x['twist']}\n   Why: {x['why_watch']}")
        choice = input("\nType a number to pick, q to quit, or say what you want different: ").strip()
        if choice.lower() == "q":
            return
        if choice.isdigit() and 1 <= int(choice) <= len(ideas):
            return save(ideas[int(choice) - 1])
        note = choice

if __name__ == "__main__":
    main()