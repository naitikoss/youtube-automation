"""Step 5c: fetch the planned sounds from Freesound, save them, and write their metadata.
Needs in .env:   FREESOUND_KEY=your_api_key        (get one at https://freesound.org/apiv2/apply)
Optional .env:   FREESOUND_ALLOW_BY=1              (also allow CC BY sounds; their credit goes to attribution.txt)
By default only CC0 sounds are used. Non-commercial and other licences are always skipped.

Sounds are saved once in assets/sounds/library and described in assets/sounds/sounds.json, so a later
video that asks for the same sound reuses the file and makes no new request.
For this video it writes sound_cues.json (what the editor reads) and attribution.txt.
Uses the high-quality preview (mp3). Downloading originals needs OAuth2 login and is not used here.
Run with the normal Python."""
import array, json, math, re, shutil, subprocess, time, urllib.error, urllib.parse, urllib.request
from s1_topic import ROOT, read

API = "https://freesound.org/apiv2"
LIB = ROOT / "assets/sounds/library"
INDEX = ROOT / "assets/sounds/sounds.json"
FFMPEG = shutil.which("ffmpeg")
FIELDS = "id,name,description,tags,duration,license,username,previews,avg_rating,num_ratings,num_downloads"
RANGE = {"loop": "[8 TO 120]", "oneshot": "[0.2 TO 10]"}

def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")[:50]

def env():
    return dict(l.strip().split("=", 1) for l in read(".env").splitlines() if "=" in l and not l.strip().startswith("#"))

def api_get(path, params, key):
    req = urllib.request.Request(f"{API}{path}?{urllib.parse.urlencode(params)}",
                                 headers={"Authorization": "Token " + key})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:                        # asked to slow down
                wait = int(e.headers.get("Retry-After") or 30)
                print(f"  Freesound asks us to wait {wait} s...")
                time.sleep(min(wait, 120))
                continue
            raise

def download(url, path):
    temp = path.with_suffix(".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "story-agent"}), timeout=120) as r, \
            open(temp, "wb") as f:
        shutil.copyfileobj(r, f)
    temp.replace(path)

def license_info(url):
    """(label, attribution_required) for a licence we may use, otherwise None."""
    u = str(url).lower()
    if "publicdomain/zero" in u:
        return "CC0 1.0", False
    m = re.search(r"/licenses/by/(\d\.\d)", u)
    return (f"CC BY {m.group(1)}", True) if m else None            # by-nc and others are rejected

def pick(results, kind, allow_by):
    good = []
    for r in results:
        lic = license_info(r.get("license"))
        if not lic or (lic[1] and not allow_by):
            continue
        if not (r.get("previews") or {}).get("preview-hq-mp3"):
            continue
        d = float(r.get("duration") or 0)
        if (kind == "loop" and d < 8) or (kind == "oneshot" and d > 10):
            continue
        rating = (r.get("avg_rating") or 3.0) if (r.get("num_ratings") or 0) >= 2 else 3.0
        score = rating + min(r.get("num_downloads") or 0, 500) / 250 + (0 if lic[1] else 0.5)
        good.append((score, r, lic))
    return max(good, key=lambda x: x[0]) if good else None

def analyze(path):
    """Loudness and event time, measured with FFmpeg. None when FFmpeg is missing."""
    if not FFMPEG:
        return None
    run = subprocess.run([FFMPEG, "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", "8000",
                          "-f", "s16le", "-"], capture_output=True)
    if run.returncode or len(run.stdout) < 800:
        return None
    samples = array.array("h")
    samples.frombytes(run.stdout[: len(run.stdout) // 2 * 2])
    win, levels = 400, []                                   # 50 ms windows
    for i in range(0, len(samples) - win + 1, win):
        rms = math.sqrt(sum(x * x for x in samples[i:i + win]) / win)
        levels.append(20 * math.log10(max(rms, 1) / 32768))
    if not levels:
        return None
    mean = sum(levels) / len(levels)
    spread = math.sqrt(sum((x - mean) ** 2 for x in levels) / len(levels))
    loud = max(levels)
    onset = next(i for i, x in enumerate(levels) if x >= loud - 6)      # where the event starts
    quiet = sorted(levels)[len(levels) // 4]
    total = math.sqrt(sum(x * x for x in samples) / len(samples))
    return {"mean_db": round(20 * math.log10(max(total, 1) / 32768), 1),
            "peak_db": round(20 * math.log10(max(max(abs(x) for x in samples), 1) / 32768), 1),
            "loudness_spread_db": round(spread, 1),
            "event_time": round(onset * 0.05, 2),
            "event_above_quiet_db": round(loud - quiet)}

def fetch(query, kind, key, allow_by):
    """Search, choose, download, describe. Returns metadata or None."""
    data = api_get("/search/text/", {"query": query, "filter": f"duration:{RANGE[kind]}",
                                     "fields": FIELDS, "page_size": 30}, key)
    choice = pick(data.get("results", []), kind, allow_by)
    if not choice:
        return None
    _, r, lic = choice
    file = LIB / f"{slug(query)}_{kind}.mp3"
    download(r["previews"]["preview-hq-mp3"], file)
    meta = {"freesound_id": r["id"], "title": r.get("name"), "kind": kind, "query": query,
            "file": file.relative_to(ROOT).as_posix(), "duration": round(float(r["duration"]), 2),
            "description": " ".join(re.sub(r"<[^>]+>", " ", r.get("description") or "").split())[:200],
            "tags": (r.get("tags") or [])[:10], "license": lic[0], "license_url": r.get("license"),
            "attribution_required": lic[1], "creator": r.get("username"),
            "page": f"https://freesound.org/s/{r['id']}/", "analysis": analyze(file)}
    if kind == "loop" and meta["analysis"]:
        meta["loop_steady"] = meta["analysis"]["loudness_spread_db"] <= 4.0
    return meta

def main():
    folders = sorted(p for p in (ROOT / "videos").iterdir()
                     if (p / "sound_plan.json").exists() and (p / "sound_plan.json").stat().st_size)
    if not folders:
        return print("No sound_plan.json found. Run step 5b (s5b_sound_plan.py) first.")
    folder = folders[-1]
    cfg = env()
    key = cfg.get("FREESOUND_KEY", "")
    if not key:
        return print("Add your key to .env as  FREESOUND_KEY=...  (apply at https://freesound.org/apiv2/apply)")
    allow_by = cfg.get("FREESOUND_ALLOW_BY", "0") == "1"
    print("Video:", folder.name, "| licences:", "CC0 and CC BY" if allow_by else "CC0 only")
    if not FFMPEG:
        print("WARNING: FFmpeg not found, so loudness and event times will not be measured.")

    plan = json.loads((folder / "sound_plan.json").read_text(encoding="utf-8-sig"))
    index = json.loads(INDEX.read_text(encoding="utf-8-sig")) if INDEX.exists() else {}
    LIB.mkdir(parents=True, exist_ok=True)

    wanted = [("loop", a) for a in plan.get("ambience", [])] + [("oneshot", e) for e in plan.get("effects", [])]
    metas, missing = {}, []
    for kind, item in wanted:
        ckey = f"{slug(item['query'])}_{kind}"
        meta = index.get(ckey)
        if meta and (ROOT / meta["file"]).exists():
            print(f"  have   {item['name']:<18} (reused)")
        else:
            try:
                meta = fetch(item["query"], kind, key, allow_by)
                time.sleep(1.2)                                   # stay under the request limits
            except urllib.error.HTTPError as e:
                print(f"  ERROR  {item['name']}: Freesound answered {e.code} {e.reason}")
                if e.code in (401, 403):
                    return print("The API key was refused. Check FREESOUND_KEY in .env.")
                meta = None
            except OSError as e:
                print(f"  ERROR  {item['name']}: {e}")
                meta = None
            if meta:
                index[ckey] = meta
                INDEX.write_text(json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8")
                print(f"  got    {item['name']:<18} {meta['license']}, {meta['duration']} s, \"{meta['title']}\"")
        if meta:
            metas[(kind, item["name"])] = meta
        else:
            missing.append({"kind": kind, "name": item["name"], "query": item["query"]})
            print(f"  MISSING {item['name']:<17} no usable result for '{item['query']}'")

    cues = {"ambience": [], "effects": [], "missing": missing}
    for a in plan.get("ambience", []):
        m = metas.get(("loop", a["name"]))
        if m:
            cues["ambience"].append({**{k: a[k] for k in ("name", "scenes", "volume")}, "file": m["file"],
                                     "duration": m["duration"], "title": m["title"],
                                     "loop_steady": m.get("loop_steady"), "analysis": m["analysis"]})
    for e in plan.get("effects", []):
        m = metas.get(("oneshot", e["name"]))
        if m:
            cues["effects"].append({**{k: e[k] for k in ("name", "scene", "cue_word", "volume")}, "file": m["file"],
                                    "duration": m["duration"], "title": m["title"],
                                    "event_time": (m["analysis"] or {}).get("event_time", 0.0),
                                    "analysis": m["analysis"]})
    (folder / "sound_cues.json").write_text(json.dumps(cues, indent=2, ensure_ascii=False), encoding="utf-8")

    credits = sorted({f'Sound: "{m["title"]}" by {m["creator"]} ({m["page"]}), {m["license"]}'
                      for m in metas.values() if m["attribution_required"]})
    credit_file = folder / "attribution.txt"
    if credits:
        credit_file.write_text("\n".join(credits), encoding="utf-8")
    elif credit_file.exists():
        credit_file.unlink()

    print(f"\nSaved {folder / 'sound_cues.json'}: {len(cues['ambience'])} ambience, {len(cues['effects'])} effects, "
          f"{len(missing)} missing.")
    if credits:
        print("These sounds need credit. Paste attribution.txt into the video description:")
        print("\n".join("  " + c for c in credits))
    for a in cues["ambience"]:
        if a["loop_steady"] is False:
            print(f"Note: '{a['name']}' is not steady in loudness, so it may not loop smoothly. Listen to it.")
    if missing:
        print("For missing sounds, change the 'query' in sound_plan.json and run this step again.")

if __name__ == "__main__":
    main()