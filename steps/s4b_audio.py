"""Step 4b: make the audio from voice_script.json with Chatterbox Turbo. Run with the ttsenv Python.
One file per scene: audio/scene_001.wav. Existing files are skipped, so you can stop and continue.
Optional number: make only that many new scenes (a test), e.g.  s4b_audio.py 3

Voices: assets/voices/<speaker>.wav (longer than 5 seconds). Without its own clip a speaker gets a voice from
the library of its voice type (man_1.wav, man_2.wav, woman_1.wav, boy_1.wav ...), saved in voice_cast.json,
and at last narrator.wav. See voicebank.py.
Optional assets/voices/voices.json: share a clip and shape a voice after it is spoken (needs FFmpeg), for example
  {"narrator": {"pitch": -2, "bass": 6}, "bhim": {"voice": "man", "pitch": -1}, "children": {"pitch": 3}}
  pitch = semitones up or down, bass = dB boost.  Segment speeds from the voice script also need FFmpeg."""
import json, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import torch
import torchaudio as ta
from chatterbox.tts_turbo import ChatterboxTurboTTS
from s1_topic import ROOT, latest_video
from voicebank import assign, load_cast, resolve, save_cast

VOICES = ROOT / "assets/voices"
FFMPEG = shutil.which("ffmpeg")
MAX_WORDS = 40
warned = set()

def warn(key, message):
    if key not in warned:
        warned.add(key)
        print("WARNING:", message)

def voice_path(speaker, voice_type, cfg, cast):
    path, how = resolve(speaker, voice_type, cfg, cast)
    if how == "narrator" and speaker != "narrator":
        warn("fallback-" + speaker, f"no clip for {speaker} or its type '{voice_type}', using narrator.wav")
    if path is None:
        warn("novoice", "no voice clip found, using the default voice")
    return path

def chunks(text):
    """Split long text at sentence ends, so each piece is short enough for good quality."""
    pieces, cur = [], []
    for s in re.split(r"(?<=[.!?…])\s+", text.strip()):
        if cur and len(" ".join(cur + [s]).split()) > MAX_WORDS:
            pieces.append(" ".join(cur))
            cur = []
        cur.append(s)
    return pieces + [" ".join(cur)] if cur else pieces

def shape(wav, sr, speed, pitch, bass):
    """Change speed, pitch and bass with FFmpeg. Without FFmpeg the audio stays as spoken."""
    filters = []
    if pitch:
        r = 2 ** (pitch / 12)
        filters += [f"asetrate={int(sr * r)}", f"aresample={sr}", f"atempo={1 / r:.5f}"]
    if abs(speed - 1) > 0.01:
        filters.append(f"atempo={speed}")
    if bass:
        filters.append(f"bass=g={bass}")
    if not filters:
        return wav
    if not FFMPEG:
        warn("ffmpeg", "FFmpeg not found, so speed, pitch and bass changes are skipped")
        return wav
    with tempfile.TemporaryDirectory() as d:
        a, b = Path(d) / "in.wav", Path(d) / "out.wav"
        ta.save(str(a), wav, sr)
        run = subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(a), "-af", ",".join(filters), str(b)])
        if run.returncode != 0:
            warn("ffmpeg-fail", "FFmpeg failed on a segment, using it unchanged")
            return wav
        out, out_sr = ta.load(str(b))
    if out_sr != sr:
        out = ta.functional.resample(out, out_sr, sr)
    return out[:1]

def silence(model, seconds):
    return torch.zeros(1, int(model.sr * seconds))

def make_scene(model, scene, styles, pause_after, cast):
    parts = []
    segs = scene["segments"]
    for i, g in enumerate(segs):
        extra = {}
        path = voice_path(g["speaker"], g.get("voice", ""), styles, cast)
        if path:
            extra["audio_prompt_path"] = str(path)
        wav = torch.cat([model.generate(c, **extra) for c in chunks(g["text"])], dim=1)
        st = styles.get(g["speaker"], {})
        wav = shape(wav, model.sr, float(g.get("speed", 1.0)), float(st.get("pitch", 0)), float(st.get("bass", 0)))
        parts.append(wav)
        last = i == len(segs) - 1
        parts.append(silence(model, pause_after if last and pause_after is not None else float(g.get("gap_after", 0.3))))
    return torch.cat(parts, dim=1)

def main():
    folder = latest_video("voice_script.json")
    if not folder:
        return print("No voice_script.json found. Run step 4 (s4_audio.py) first.")
    scenes = json.loads((folder / "voice_script.json").read_text(encoding="utf-8-sig"))
    plan = folder / "scenes.json"                       # scene pauses from step 3, if the scenes match
    pauses = {}
    if plan.exists() and plan.stat().st_size:
        planned = json.loads(plan.read_text(encoding="utf-8-sig"))
        if [p["narration"] for p in planned] == [s["narration"] for s in scenes]:
            pauses = {p["id"]: p.get("pause_after") for p in planned}
    cfg = VOICES / "voices.json"
    styles = json.loads(cfg.read_text(encoding="utf-8-sig")) if cfg.exists() else {}

    seen = {}
    for s in scenes:
        for g in s["segments"]:
            seen.setdefault(g["speaker"], g.get("voice", ""))
    cast = assign(seen, styles, load_cast(folder))
    save_cast(folder, cast)
    print("Voices:")
    for sp, vt in seen.items():
        path, how = resolve(sp, vt, styles, cast)
        print(f"  {sp:<14} -> {path.name if path else 'default voice'} ({how})")

    (folder / "audio").mkdir(exist_ok=True)
    todo = [s for s in scenes if not (folder / "audio" / f"scene_{s['id']:03d}.wav").exists()]
    if len(sys.argv) > 1:
        todo = todo[:int(sys.argv[1])]
    if not todo:
        return print("All audio already made.")

    print(f"{folder.name}: making {len(todo)} scenes. Loading the voice model...")
    model = ChatterboxTurboTTS.from_pretrained(device="cpu", nano=True)
    start, seconds = time.time(), 0.0
    for n, s in enumerate(todo, 1):
        audio = make_scene(model, s, styles, pauses.get(s["id"]), cast)
        final = folder / "audio" / f"scene_{s['id']:03d}.wav"
        temp = final.with_name("temp.wav")
        ta.save(str(temp), audio, model.sr)
        temp.replace(final)                             # no half-written files
        seconds += audio.shape[1] / model.sr
        spent = time.time() - start
        print(f"{n}/{len(todo)} {final.name}  about {spent / n * (len(todo) - n) / 60:.0f} min left")
    print(f"Made {seconds:.0f} s of audio in {(time.time() - start) / 60:.1f} min")

if __name__ == "__main__":
    main()