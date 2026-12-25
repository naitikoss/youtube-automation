# YouTube Story Automation

A semi-automatic pipeline that turns **one topic** into a **narrated picture-book story video**:
one long video for YouTube (8 to 10 minutes, 16:9) and several short parts for YouTube Shorts and
Instagram (about 1.5 minutes each, 9:16).

It is built to run on an ordinary Windows laptop **without a graphics card**. Language models are used only
for writing and planning; voices, pictures, sounds and the final video are made by plain code.

> This file is written so that a person, or **any AI assistant picking up the project**, can understand
> the whole thing without the original conversations. Read sections 1 to 4 first, and section 8 before
> changing any code.

---

## 1. Objective

### What we want to get

1. A repeatable way to publish **story videos on a schedule** with little manual work per video.
2. A recognisable **series format**: an old village storyteller tells the children a different story every
   night, ends with a riddle, and gives the answer at the start of the next video. People come back for the answer.
3. **Every video gets better than the last.** Feedback is stored (`memory/lessons.md`), and later the
   channel statistics will be read to suggest improvements.
4. **Reuse.** Voices, characters, places and sounds are made once and reused in every later video.

### How a video is made, in one paragraph

A topic is chosen -> an AI writes a script of about 1,300 to 1,500 words -> the script is split into
about 10-second scenes -> each scene gets a plan (who is shown, where, camera shot, emotion) -> the script is
rewritten as a *voice script* (who speaks, tags, speed, pauses) -> Chatterbox TTS speaks it with a different
voice per character -> pictures are assembled from ready-made art -> sounds are fetched from Freesound -> an
editor (not built yet) joins everything into the long video -> the long video is cut into shorts with a recap
and a teaser -> everything is uploaded and the results are measured.

### Principles

- **Human in the loop.** A person approves the topic, the script, the pictures and the final video.
  YouTube can refuse monetisation of mass-produced, repetitive content, so every video needs real review.
- **The narration never changes after the script is approved.** Captions, timing and audio are all matched to
  the exact words. Later steps may add tags and punctuation, never words.
- **One file per stage, in plain JSON/Markdown.** Any step can be re-run alone. Existing outputs are skipped,
  so a crash or a shutdown never costs a whole run.
- **AI writes and plans, code produces.** AI output is always checked by code (names, word counts,
  allowed values) before it is used.
- **No surprises with rights.** Voices only with permission, sounds only with a suitable licence.

### Non-goals

- Not a fully autonomous channel. Publishing is gated by a person.
- No AI image or video generators are required (they may be added later for special pictures).
- No celebrity or real-person voice cloning.

---

## 2. Status

| Part | Status |
|---|---|
| s1 topic, s2 script, s2b prepare, s3 scenes | Written and run by the owner on real videos |
| s4 voice script (`s4_audio.py`) | Written and run. Known issue: very long requests can hang (see section 8) |
| s4b audio generation (`s4b_audio.py`) | Written. Tested with a fake model; needs real-voice listening tests |
| voicebank (voice library and casting) | Written, tested with the owner's real file names |
| s5 images (`s5_images.py`) | Written. Output looks flat: no props or effects, one art per character |
| s5b sound plan, s5c Freesound fetch | Written. Tested against a **fake** Freesound, not the real API |
| `agent.py` (the runner that calls every step) | **Not built** (empty file) |
| s4c alignment (word timings, pause trimming, pace check) | **Not built** |
| s6 video editing | **Not built** |
| s7 shorts, s8 upload and statistics | **Not built** |
| Series bible (same storyteller and children in every video) | Idea, not built |

---

## 3. Architecture

### 3.1 The pipeline

```mermaid
flowchart TD
    T[topic_prompt.md + lessons.md] --> S1[s1_topic: ideas, you pick one]
    S1 --> S2[s2_script: script.md with RIDDLE and ANSWER]
    S2 --> S2B[s2b_prepare: narration.md, riddle.md, story_bible.json]
    S2B --> S3[s3_scenes: scenes.json]
    S2 --> S4[s4_audio: voice_script.json]
    S2B --> S4
    S4 --> S4B[s4b_audio: audio/scene_NNN.wav]
    S3 --> S5[s5_images: images/scene_NNN.png]
    S3 --> S5B[s5b_sound_plan: sound_plan.json]
    S5B --> S5C[s5c_sound_fetch: sound_cues.json + library]
    S4B --> S4C[s4c align: word timings - planned]
    S4C --> S6[s6 video editing - planned]
    S5 --> S6
    S5C --> S6
    S6 --> S7[s7 shorts - planned]
    S6 --> S8[s8 upload + statistics - planned]
    S7 --> S8
    S8 --> L[lessons.md and stats.csv feed the next video]
```

Steps `s4/s4b`, `s5` and `s5b/s5c` only need `scenes.json`, so they can run in any order or in parallel.
The planned video step needs all three.

### 3.2 Components

| Component | What it is |
|---|---|
| **LLM gateway** | OmniRoute, a local OpenAI-compatible server (`http://localhost:20128/v1`). The model name `combo-1` is a fallback chain of models, so answers can differ in quality; keep only good writing models in it. |
| **TTS** | Chatterbox **Turbo** (nano), run on the CPU. It clones a voice from a reference clip. It reads paralinguistic tags such as `[sigh]`. |
| **Pictures** | Python (Pillow) places transparent character PNGs on background PNGs. |
| **Sounds** | Freesound API: search, licence check, download of the HQ preview mp3, loudness measured with FFmpeg. |
| **Editing** (planned) | FFmpeg (and possibly MoviePy) with slow zooms, captions from word timings, and the sound mix. |
| **Alignment** (planned) | faster-whisper for word timings. |
| **Memory** | `memory/lessons.md` (rules learned from feedback, read by every prompt), `videos.csv`, `riddles.csv`, `stats.csv`. |

### 3.3 Two Python environments

- **Normal Python**: every step except `s4b_audio.py`. It uses only the standard library, except `s5_images.py`
  which needs `Pillow`.
- **The Chatterbox environment (`ttsenv`)**: `s4b_audio.py` only. It needs torch, torchaudio and chatterbox.
  Run it with that environment's Python, for example
  `C:\Users\<you>\Downloads\chatterbox\ttsenv\Scripts\python.exe steps\s4b_audio.py`.
  Because the steps import each other (`s1_topic`, `voicebank`), keep them standard-library only.

### 3.4 Repository layout

```
agent.py              runner (not built yet)
config.yaml           language, voice, video size (not read by the steps yet)
.env                  keys - NEVER commit. See .env.example
requirements.txt
steps/                one script per step, plus voicebank.py (voice library) and shared helpers in s1_topic.py
prompts/              the instructions given to the AI at each step (edit these to change behaviour)
memory/               lessons.md, videos.csv, riddles.csv, stats.csv
assets/
  voices/             reference clips (see 5.1)
  characters/         transparent PNGs (see 5.2)
  backgrounds/        1920x1080 PNGs (see 5.3)
  sounds/             library/ (downloaded mp3) and sounds.json (their metadata)
  music/              background tracks (for the video step)
videos/
  001_some_title/     everything for one video
```

Folder per video, written by the steps:

```
videos/001_the_red_thread/
  topic.md              s1   chosen idea
  script.md             s2   spoken text, then a line  =====  then RIDDLE / ANSWER
  narration.md          s2b  spoken text only (no riddle answer). Source of truth for scenes
  riddle.md             s2b  riddle and answer (never voiced)
  story_bible.json      s2b  characters, places, art style, which appear in which part
  scenes.json           s3   one entry per ~10 s scene
  voice_script.json     s4   per scene: speaking segments
  voice_cast.json       s4   which library voice speaks for which character
  audio/scene_001.wav   s4b
  images/scene_001.png  s5
  sound_plan.json       s5b  what sounds the story needs
  sound_cues.json       s5c  resolved sounds with files, volumes, event times (read by the editor)
  attribution.txt       s5c  credit lines for CC BY sounds (paste into the video description)
  clips/ output/ shorts/      planned
```

### 3.5 What each step does

| Step | File | Input | Does | Output |
|---|---|---|---|---|
| 1 | `s1_topic.py` | `prompts/topic_prompt.md`, lessons, `videos.csv` | Asks the AI for 8 ideas, you pick or ask for different ones | new video folder, `topic.md` |
| 2 | `s2_script.py` | `topic.md`, `prompts/script_prompt.md` | Writes the whole script, you approve or ask for changes | `script.md` |
| 2b | `s2b_prepare.py` | `script.md`, `prompts/bible_prompt.md` | Splits off the riddle. Builds the story bible **part by part** (about 230 words, about 1.5 min each). A character's look is fixed the first time he is described | `narration.md`, `riddle.md`, `story_bible.json` |
| 3 | `s3_scenes.py` | `narration.md`, bible, `prompts/scene_prompt.md` | **Python** splits the text into scenes (about 25 words, never across a blank line). The AI only plans each scene | `scenes.json` |
| 4 | `s4_audio.py` | `script.md` (without the riddle answer), bible, `prompts/audio_prompt.md` | The AI turns each scene into speaking segments with speaker, tags, speed and gaps. Code checks that the **words are unchanged** | `voice_script.json`, `voice_cast.json` |
| 4b | `s4b_audio.py` | `voice_script.json`, voice library | Speaks every segment with the right reference voice, shapes speed/pitch/bass with FFmpeg, joins segments and pauses | `audio/scene_NNN.wav` |
| 5 | `s5_images.py` | `scenes.json`, art | Composes one 1920x1080 picture per scene from the shot type. Missing art becomes a labelled placeholder and is listed | `images/scene_NNN.png` |
| 5b | `s5b_sound_plan.py` | `scenes.json`, `prompts/sound_prompt.md` | The AI picks ambience for runs of scenes and short effects tied to a word | `sound_plan.json` |
| 5c | `s5c_sound_fetch.py` | `sound_plan.json`, Freesound key | Searches, checks the licence, downloads, measures loudness and event time, reuses earlier downloads | `sound_cues.json`, `assets/sounds/sounds.json`, `attribution.txt` |

Every step prints which video it works on. By default it is **the video you worked on last**. To pin another
one, put `VIDEO=001_folder_name` in `.env`.

### 3.6 Key design decisions (and why)

- **Python splits scenes, not the AI.** The AI used to be able to drop or reword text. Now the words are
  fixed and the AI only describes each scene.
- **A blank line in the script is a hard scene boundary**, so a scene never mixes the storyteller's frame
  with the story he tells. The script prompt must keep placing blank lines at every change of place, time or narrator.
- **Bible per part, master list of characters.** One bible for a whole video was too small, and one per
  part would let looks drift. So there is one master entry per name (its look is never overwritten) and each part
  lists who appears in it. Names are normalised to `lowercase_with_underscores` everywhere.
- **Voice script keeps the words.** The AI may only change punctuation and add allowed tags. Code compares the
  words, retries scenes that changed, and as a last resort falls back to plain narrator text.
- **Emotion without `exaggeration`.** Chatterbox Turbo ignores `exaggeration` and `cfg_weight` (they belong to the
  older 500M model, which has no tags). Emotion therefore comes from tags, sentence style, per-segment speed and gaps.
- **Voice library with casting.** Characters get a voice from the pool of their *voice type* (man, woman, old_man,
  old_woman, boy, girl, children), different characters get different voices, and the choice is saved per video.
- **Freesound previews.** Search and preview download need only an API key. Original files need OAuth2, so the HQ
  preview mp3 is used. Default licence filter is **CC0 only**.

---

## 4. Data formats (contracts between steps)

If you change one of these, change every step that reads it.

**`story_bible.json`**
```json
{
  "style": "soft storybook watercolor, warm lantern light",
  "characters": {
    "tara": {"role": "main character", "voice": "girl", "look": "girl of 12, long black braid, yellow kurta"}
  },
  "backgrounds": {
    "village_fire": {"look": "night, orange bonfire in a mud-house village"}
  },
  "parts": [{"part": 1, "characters": ["tara"], "backgrounds": ["village_fire"]}]
}
```
`voice` is one of `man, woman, old_man, old_woman, boy, girl, children`.

**`scenes.json`** (list)
```json
{"id": 5, "part": 1, "narration": "...exact words...",
 "emotion": "tense", "exaggeration": 0.6, "cfg_weight": 0.4, "pause_after": 0.6,
 "characters": ["tara"], "background": "tara_home", "shot": "close-up",
 "picture": "Tara stares as the lantern flashes red.",
 "character_looks": {"tara": "..."}, "background_look": "...", "style": "..."}
```
- `emotion`: `calm, tense, scared, sad, excited`. `pause_after`: 0.2 to 0.8 seconds.
- `shot`: `wide, medium, close-up, over-shoulder, pov, detail, low-angle, high-angle`. `pov` and `detail` show no character.
- `exaggeration` and `cfg_weight` are stored but **not used** by Turbo.

**`voice_script.json`** (list, one per scene)
```json
{"id": 14, "narration": "...whole scene text...",
 "segments": [
   {"speaker": "leo", "voice": "boy", "text": "Father! Please help me!", "emotion": "scared", "speed": 0.9, "gap_after": 0.3},
   {"speaker": "narrator", "voice": "narrator", "text": "It was Leo, his son.", "emotion": "scared", "speed": 0.9, "gap_after": 0.1}]}
```
- Allowed tags: `[laugh] [chuckle] [sigh] [gasp] [groan] [sniff] [shush] [cough] [clear throat]`. Anything else is removed.
- `speed` is clamped to 0.85 to 1.1, `gap_after` to 0.05 to 0.7 seconds.
- **`narration` is the caption/timing text and must not be edited.** Audio is made from `segments`.
- `narrator` is the old storyteller's fixed voice; any character whose bible role contains "storyteller" is mapped to it.

**`voice_cast.json`**: `{"bhim": "man2", "leo": "malekid1"}`. Edit it to change who gets which voice, then delete that
character's scene `.wav` files.

**`sound_plan.json`**
```json
{"ambience": [{"name": "bonfire_night", "query": "bonfire crackling night", "scenes": [1, 2, 15], "volume": 0.1}],
 "effects":  [{"name": "temple_bell", "query": "temple bell", "scene": 11, "cue_word": "bell", "volume": 0.45}]}
```
Volumes are relative to the narration (1.0).

**`sound_cues.json`** (read by the editor): ambience items with `file, scenes, volume, duration, loop_steady`;
effects with `file, scene, cue_word, volume, event_time` (seconds from the start of the file to the moment of the sound,
so the editor can place it exactly on the cue word); and a `missing` list.

**`assets/sounds/sounds.json`**: one entry per downloaded sound with `title, creator, licence, licence_url,
attribution_required, page, tags, duration, analysis{mean_db, peak_db, loudness_spread_db, event_time}`.

**`assets/voices/voices.json`** (optional): per character or voice, shape and aliases.
```json
{"narrator": {"pitch": -2, "bass": 6}, "bhim": {"voice": "man3", "pitch": -1}}
```
`pitch` in semitones, `bass` in dB. Both need FFmpeg.

---

## 5. Assets

All assets are shared by every video. Names must match the names in `story_bible.json`
(lowercase, underscores). Each step prints what is missing.

### 5.1 `assets/voices/`
- WAV (mp3 and flac also work), **one speaker**, longer than 5 seconds, 10 to 20 seconds is best, clean, no music.
- `narrator.wav`: the old storyteller (warm, deep, slow). Used in every video.
- The library is read flexibly (capitals, underscores and `.wav/.mp3/.flac` do not matter):

| Voice type | File names understood |
|---|---|
| man | `man`, `man1`, `man_2`, `men1` ... |
| woman | `woman`, `women1` ... |
| old_man | `old_man`, `oldman1` ... |
| old_woman | `old_woman`, `oldwoman1`, `oldwomen1` ... |
| boy | `boy`, `malekid1` ... |
| girl | `girl`, `femalekid1` ... |
| children | `children`, `kids` (otherwise boy and girl voices are used) |

- Resolution order for a character: own clip (`<name>.wav`) -> alias in `voices.json` -> cast voice -> first voice of its type
  (or the next best type) -> `narrator`.
- **Only use voices you have permission to clone.** Keep a note of the source and permission for every clip.

### 5.2 `assets/characters/`
Transparent PNG, one full-body standing figure, one consistent art style, for example `tara.png`.
Optional emotion versions: `tara_scared.png` (`calm, tense, scared, sad, excited`). A group is one PNG with all members.

### 5.3 `assets/backgrounds/`
Landscape 1920x1080 PNG, one per place. Leave the lower middle fairly empty, because characters stand there.

### 5.4 `assets/sounds/` and `assets/music/`
`sounds/` is filled by `s5c_sound_fetch.py`; do not edit it by hand. `music/`: 3 to 5 instrumental tracks (calm, tense, sad,
triumphant) with a licence that allows monetised video. Only these licences are accepted for sounds: CC0, and CC BY
if `FREESOUND_ALLOW_BY=1` (credit then goes to `attribution.txt`). Non-commercial licences are always rejected.

---

## 6. Setup and running

### Requirements
- Windows with Python 3.10+, FFmpeg on the PATH, and `pip install pillow`.
- The Chatterbox environment (`ttsenv`) with torch, torchaudio and chatterbox (Turbo, `nano=True`).
- OmniRoute running locally with a combo that works for long, structured answers.
- A Freesound API key (https://freesound.org/apiv2/apply).

### `.env` (copy `.env.example`, one `KEY=value` per line, no spaces around `=`, no quotes)
```
OMNIROUTE_URL=http://localhost:20128/v1
OMNIROUTE_KEY=...
OMNIROUTE_MODEL=combo-1
FREESOUND_KEY=...
FREESOUND_ALLOW_BY=0
# VIDEO=001_folder_name      pins the video all steps work on
```

### Run (in this order)
```powershell
cd story_agent
python steps\s1_topic.py            # pick a topic
python steps\s2_script.py           # write and approve the script
python steps\s2b_prepare.py         # riddle split + story bible (open story_bible.json and check it)
python steps\s3_scenes.py           # scenes.json
python steps\s4_audio.py            # voice_script.json + the list of voices and missing clips
& "<path>\ttsenv\Scripts\python.exe" steps\s4b_audio.py 3     # first 3 scenes as a test; drop the 3 for all
python steps\s5_images.py           # pictures (prints the art still needed)
python steps\s5b_sound_plan.py
python steps\s5c_sound_fetch.py
```
Re-running a step asks before replacing its output. To redo one scene of audio, delete its `audio\scene_NNN.wav`.

---

## 7. Prompts (the AI's instructions)

| File | Used by | Purpose |
|---|---|---|
| `prompts/topic_prompt.md` | s1 | audience, genre, what makes a topic gripping |
| `prompts/script_prompt.md` | s2 | story rules, the series frame, riddle, blank lines at scene changes, dialogue |
| `prompts/bible_prompt.md` | s2b | characters (fixed look, voice type), places, art style |
| `prompts/scene_prompt.md` | s3 | emotion, pause, characters, background, shot, picture for each scene |
| `prompts/audio_prompt.md` | s4 | speakers, tags, speed, gaps, never change words |
| `prompts/sound_prompt.md` | s5b | ambience, effects, cue words |
| `prompts/shorts_prompt.md` | s7 | recap at the start and teaser at the end of each short (planned) |

Every prompt also receives `memory/lessons.md`. Edit the prompts, not the code, to change the style of the output.

---

## 8. Guide for AI assistants and contributors

Follow these rules when you change anything:

1. **Never change narration words** after `script.md` is approved. Only punctuation and the allowed tags may change in `voice_script.json`.
2. **Never trust AI output.** Validate names, numbers and allowed values in code. Accept small differences in layout, and print what the
   model said when it fails. Check the existing `tidy()` and `clean()` functions before adding new parsing.
3. **Names are `lowercase_with_underscores`** everywhere (characters, backgrounds, sounds). Use `slug()`.
4. **Keep steps resumable and idempotent**: write to a temporary file and rename, skip existing outputs, ask before replacing.
5. **Keep `steps/` standard-library only** (except `s5_images.py`, which needs Pillow, and `s4b_audio.py`, which runs in `ttsenv`).
6. **Select the video with `latest_video(...)`** from `s1_topic.py`. Never sort folder names, because the placeholder
   `001_topic_name` and equal numbers made the wrong folder win in the past.
7. **Do not commit secrets, voice clips, downloaded sounds or generated media.** See `.gitignore`.
8. **Do not claim a step works unless it was run.** Say what was tested with a fake model and what ran for real.
9. When you add a field to a JSON file, document it in section 4 and keep older files working or print a clear message.

### Known issues and lessons learned

- **Long single requests can hang.** `s4_audio.py` sends the whole script in one request. For 70+ scenes the answer is long and
  OmniRoute may take many minutes; Python's `timeout` applies to each wait, not to the total, so nothing is printed.
  *Fix in progress:* a total time limit with a "still waiting" message every minute, and batches of about 25 scenes with the whole
  story given as context.
- **The model rarely uses tags** (often zero in 70 scenes) even when asked for 12 to 18. Tags can be added by hand in `voice_script.json`,
  or a separate "tag pass" can be added.
- **Scripts had little dialogue**, so most lines stayed with the narrator. `script_prompt.md` needs rules for spoken lines in straight quotes.
  Sound words written as text ("Dong.", "CRACK!") get spoken and duplicated by the real sound effect, so they should be described instead.
- **Models rename things** (`Leo`, `leo`, `Watchman Silas`). Names are normalised and unknown speakers are reported
  with a warning instead of silently using the narrator voice.
- **Pictures are flat.** Characters are fixed poses on a background: no props (a lantern, a bell), no light effects, and low-angle,
  high-angle and over-the-shoulder shots look like medium shots. Fixing this needs prop art and effects layers, or generated images for key scenes.
- **Scene splitting is by length** (about 25 words), so a long paragraph can be cut mid-thought. Better boundaries would follow the story.
- Almost every step was tested with a **fake model**. Run each against the real services and listen to the audio.

---

## 9. Roadmap

1. **Fix the long-request hang** (time limit, heartbeat, batching) in `s1_topic.ask_llm` and `s4_audio.py`.
2. **s4c alignment**: faster-whisper word timings per scene, a pace check (start near 150 to 160 words per minute), and trimming of
   over-long pauses without cutting deliberate ones before twists. Output word timings for captions and for placing sound effects.
3. **s6 video**: pictures with slow zoom and pan, captions from word timings, voice + ambience + effects (at `cue_word` using `event_time`) +
   music with ducking while someone speaks, fades between scenes, 16:9 output.
4. **s7 shorts**: cut at part boundaries (about 1.5 minutes), 9:16 crop with characters near the centre, a 5-second recap at the start,
   a teaser at the end, with modified voice lines.
5. **s8 upload and statistics**: YouTube Data API (new projects may only allow private uploads until audited), Instagram insights,
   `stats.csv`, and suggestions written to `lessons.md`. Compare after the same period (for example 7 days) and change one thing at a time.
6. **`agent.py`**: run all steps in order with approval pauses, and a per-step feedback prompt that writes to `lessons.md`.
7. **Series bible**: keep the storyteller, children and village looking the same in every video.
8. **Richer pictures**: props, light effects, extra poses, and an optional image generator for key scenes.

---

## 10. Licences and safety

- **Voices:** only use your own voice or voices whose owners gave clear permission, ideally in writing. Never clone a real or famous person without permission.
  Disclose realistic synthetic voices where YouTube requires it; the rules change, so check them.
- **Sounds:** CC0 by default. CC BY requires the credit in `attribution.txt` to go into the description. Non-commercial is rejected.
- **Music:** instrumental, with a licence that allows monetisation; keep a note of the source.
- **Secrets:** `.env` must never be committed. If a key was ever pushed, treat it as leaked and replace it.
- **Content:** suitable for all ages. Check whether a video must be marked "made for kids".