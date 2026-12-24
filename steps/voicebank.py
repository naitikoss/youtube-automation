"""Which voice clip speaks for which character. Used by s4_audio.py (report) and s4b_audio.py (audio).

Voice library in assets/voices. Names are read flexibly (capital letters, an underscore and the file type
.wav / .mp3 / .flac do not matter). For example the voices of type "man" are man.wav, man1.wav, man_2.wav ...
The other names that are understood are listed in FILE_NAMES below (for example malekid1 = a boy,
femalekid1 = a girl, women1 = a woman, oldwomen1 = an old woman).

Each character gets a voice from the pool of its voice type, different characters get different voices,
and the choice is saved in the video folder (voice_cast.json), so a re-run sounds the same.
You can edit voice_cast.json to change who gets which voice.

Order for a character: its own clip (<name>.wav) -> an alias in voices.json -> the cast voice
-> the first voice of its type (or the next best type) -> narrator"""
import json, re
from s1_topic import ROOT

VOICES = ROOT / "assets/voices"
EXTS = (".wav", ".mp3", ".flac")
VOICE_TYPES = ["man", "woman", "old_man", "old_woman", "boy", "girl", "children"]
FILE_NAMES = {                                   # type -> file name starts, in this order
    "man": ["man", "men"],
    "woman": ["woman", "women"],
    "old_man": ["old_man", "oldman"],
    "old_woman": ["old_woman", "oldwoman", "oldwomen"],
    "boy": ["boy", "malekid"],
    "girl": ["girl", "femalekid"],
    "children": ["children", "kids"]}
NEXT_BEST = {"boy": ["children", "girl"], "girl": ["children", "boy"], "children": ["boy", "girl"],
             "old_woman": ["woman"], "old_man": ["man"]}

def files():
    """{lowercase file name: path} of every voice clip."""
    if not VOICES.exists():
        return {}
    return {p.name.lower(): p for p in VOICES.iterdir() if p.suffix.lower() in EXTS}

def find(stem):
    available = files()
    for ext in EXTS:
        if (stem.lower() + ext) in available:
            return available[stem.lower() + ext]
    return None

def load_config():
    f = VOICES / "voices.json"
    return json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() else {}

def load_cast(folder):
    f = folder / "voice_cast.json"
    return json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() and f.stat().st_size else {}

def save_cast(folder, cast):
    (folder / "voice_cast.json").write_text(json.dumps(cast, indent=2, ensure_ascii=False), encoding="utf-8")

def pool(voice_type):
    """All clips of one type, in the order of FILE_NAMES and then by number."""
    found = []
    for rank, prefix in enumerate(FILE_NAMES.get(voice_type, [voice_type])):
        for name, path in files().items():
            m = re.fullmatch(rf"{re.escape(prefix)}_?(\d*)\.(wav|mp3|flac)", name)
            if m:
                found.append((rank, int(m.group(1) or 0), path))
    return [p for _, _, p in sorted(found, key=lambda x: (x[0], x[1], x[2].name))]

def candidates(voice_type):
    out = list(pool(voice_type))
    for n in NEXT_BEST.get(voice_type, []):
        out += [p for p in pool(n) if p not in out]
    return out

def own_or_alias(speaker, cfg):
    own = find(speaker)
    if own:
        return own, "own"
    entry = cfg.get(speaker)
    alias = entry.get("voice") if isinstance(entry, dict) else None
    path = find(alias) if alias else None
    return (path, "alias") if path else None

def assign(types, cfg, cast):
    """types: {speaker: voice_type} in order of first appearance. Fills cast; never changes an old entry."""
    for sp, vt in types.items():
        if sp == "narrator" or sp in cast or own_or_alias(sp, cfg) or not vt:
            continue
        cands = candidates(vt)
        if not cands:
            continue
        used = list(cast.values()) + [e.get("voice") for e in cfg.values() if isinstance(e, dict) and e.get("voice")]
        free = [p for p in cands if p.stem not in used]
        choice = free[0] if free else min(cands, key=lambda p: used.count(p.stem))   # share only when out of voices
        cast[sp] = choice.stem
    return cast

def resolve(speaker, voice_type, cfg, cast=None):
    """Returns (path or None, how). how: own, alias, cast, type, narrator or none."""
    found = own_or_alias(speaker, cfg)
    if found:
        return found
    if cast and speaker in cast and find(cast[speaker]):
        return find(cast[speaker]), "cast"
    if voice_type and voice_type != "narrator":
        c = candidates(voice_type)
        if c:
            return c[0], "type"
    narrator = find("narrator")
    return (narrator, "narrator") if narrator else (None, "none")