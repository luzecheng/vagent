---
name: make-video
description: Turn a supplied script into an animated Robot video. Route scripts to phone-native portrait Robot outputs, preserving the Chinese and English script texts, videos, and publish overview/topics together locally. Also supports the 「一笔」 and classic styles when requested. Use when the user invokes $make-video or asks to make / render / produce a video from a script (文稿做成视频、出片、做视频号视频).
---

# /make-video

Produce videos from one Chinese script with the local vagent tool. Everything stays on this computer:
never upload, post or publish anything, and never send the videos anywhere.

There are three styles. **Robot + Below-the-Moon Manim Sky Stage is the default and final form** (2026-11-26). Story and
Classic are legacy: frozen, only used when the user explicitly asks for them. Whiteboard has no code.

| Style | When | Output |
|---|---|---|
| **Robot** (default, final) | always, unless the user asks otherwise | the white-line robot walks one continuous road through the user's favourite night in colour (navy sky, soft lit clouds, green hills; `robotfilm`, the default world since 2026-11-11), stops at Codex-drawn full-colour props, acts each sentence-paced shot out with a steady camera, and presents a **continuous below-the-moon transparent Manim sky stage** (`1000×600` at `x=40, y=385`, frosted midnight glass panel, high-contrast semantic colors coral/mint/gold, bold legible Chinese/English typography) synced to the full timeline for both Chinese and English portrait 9:16 videos, while preserving the opening golden cover title (`COVER_TITLE = True`, crossfading cleanly into the sky stage after `LEAD_IN`) and clean single-language native subtitles. See **2R** |
| **Story** (legacy, frozen) | only when the user explicitly asks for 线条人 / 一笔 / 原来的故事版 | line-art story animation; see the short note in **2S**. Do not offer it. |
| **Classic** (legacy, frozen) | only when the user explicitly asks for 原来的风格 / 信息图 / 经典版 | `zh_shipinhao.mp4`, `en_x_9x16.mp4`, covers, report; see **2C**. Do not offer it. |

## 0. Find vagent

This skill lives inside the vagent folder (`<vagent>/skill/make-video`, linked into `~/.claude/skills`).
Find `<vagent>` by resolving this skill's base directory:

```bash
cd "<this skill's base directory>" && cd "$(pwd -P)/../.." && pwd
```

If `<vagent>/.venv/bin/vagent` does not exist, vagent is not installed. Do not install anything on your
own: tell the user the three steps from the README (`git clone https://github.com/luzecheng/vagent`,
`cd vagent`, `./install.sh`) and wait.

## 1. Get the script

- If the user pasted the script, save it **verbatim** to `<vagent>/scripts/<short-name>.txt`
  (create the folder if needed). Pick `<short-name>` from the script's title or first line, in Chinese
  is fine (e.g. `小习惯.txt`); it becomes the output folder name. Do not edit the wording.
- If the user gave a file path, use that file as is.
- If there is no script, ask for it. Do not write one yourself.

### Default language routing and deliverables

- Detect the source language from the supplied script. If it is Chinese, produce both the Chinese portrait Robot video (1080×1920) and the English portrait Robot video (1080×1920), with clean single-language subtitles on each video (Chinese on the Chinese video, English on the English video). Generate a faithful, natural English adaptation when the user does not supply one. Keep the Chinese source, English script, and both videos in the same episode folder.
- For a Chinese source, the final episode folder must keep exactly these publishable deliverables together: `script_zh.txt`, `script_en.txt`, the Chinese portrait video, the English portrait video, and `publish_notes.md`. `publish_notes.md` must contain, for each language, the key quote(s), theme, concise publishing overview, and topic/hashtag list. The script text files are the source/adaptation used for the corresponding videos, not a later summary.
- If it is English, produce only the English portrait Robot video (1080×1920), and keep the English source and video in the same episode folder. Do not create a Chinese version unless the user asks for one.
- For an English source, keep `script_en.txt`, the English portrait video, and `publish_notes.md` with the English publishing overview and topics.
- These are defaults; an explicit request for one language, another format, or another style overrides them.
- For multiple `Chapter` sections, keep the chapter files together in one parent folder. Create one video per chapter when the user asks for episodes; if the user asks for one complete long video, concatenate the chapter videos in order and verify that subtitles remain visible after concatenation.

## 2R. Robot style (default)

Read `<vagent>/robotfilm/robot_story.py` (top docstring) and the last episode's `robot2/beats.py` as the worked
example (`robotfilm/examples/讨论即开发_beats.py`, its props prompt next to it); shared helpers are in `robotfilm/fx.py`.
Do not stop for storyboard confirmation (the user wants the video made directly).

**Offline Robot mode (when Claude Code/Claude CLI is unavailable).** Robot production does not require an LLM at
render time: write the storyboard from the supplied script using the scene catalog, use the local configured TTS,
generate the props sheet with Codex, and run `story.render --stills` followed by `robotfilm.robot_story`. Skip the
Classic `vagent run` path's localization, LLM storyboard and LLM publish-copy calls. The Chinese Robot video can be
completed entirely offline; write `publish_notes.md` from the script manually, and make the English version only
when an English script is available. The renderer records `alignment*.json` with exact/Whisper alignment notes.

1. **Storyboard and voice.** Write `output/YYYY-MM-DD_<short-name>/storyboard.json`: narration word for word,
   `narration_en`, `highlight` / `highlight_en`, 1–3 `quote` / `quote_en`, cover fields, every shot
   `"scene": "walk"`, and an explicit `diagram_zh` / `diagram_en` for the SVG layer.
   **Shot rhythm and sentence length**: Each shot's narration must be short and punchy (ideally 10–20 Chinese characters, lasting 2.5s–4.0s). Never assign a long multi-clause sentence (>25 characters, >5s) to one single shot; split at natural commas into separate shots so visual props, poses, and Manim diagrams cut crisply. Long shots make viewers wait on static frames ("每个画面要在那里等讲完才能换") and cause visual dragging.
   Follow the language routing above: Chinese source means render `zh` and `en`; English source means render `en` only. Then run
   `<vagent>/.venv/bin/vagent episode check <folder> --phase pre-tts` and fix every 🔴 before spending time on
   TTS. After it passes, run `<vagent>/.venv/bin/python -m story.render <folder> --stills` in the background:
   it synthesizes the voice and writes the language timelines, `build/voice*.wav`, and QA reports (the slow part).
   When the local Antigravity CLI (`agy`) is available, run the default read-only semantic review before TTS:
   `.venv/bin/vagent review <folder> --lang zh --out robot2/review/antigravity_review_zh.json`.
   For Chinese episodes, review both `zh` and `en` plans when both are present. Apply only confirmed `patches` before continuing;
   the review command never edits production files or renders video. Stop before rendering when a high-severity semantic or
   visual finding is returned; report medium/low findings and continue only when they do not contradict the storyboard.
2. **Props.** Meanwhile have Codex draw one props sheet of nine objects for this episode (3 rows × 3, separate
   islands on black, full natural colour, no text) — copy `robotfilm/examples/彩色道具图提示词.txt` and change only
   the object list. Call `codex exec --skip-git-repo-check -s read-only - < prompt` (no reference image needed), copy the new image from
   `~/.codex/generated_images/` (diff the folder before/after) to `<folder>/robot2/frames/道具图_v1.png`. Look at it.
3. **Beats.** Write `<folder>/robot2/beats.py`: `PROPS` (the nine names in sheet order), `SOLID_PROPS = True` (colour
   props are cut out as solid objects), `MACHINE = None`, and
   `BEATS[shot id]` = walk seconds, pose, `stations` (props the robot stops at; `out` to remove them early),
   `fx` (code-drawn bubbles, charts, coins…). SVG diagrams are on by default in code; no flag is needed
   (`--no-svg-diagrams` is for debugging only). Use `SVG_PROPS = {...}` only for props that directly explain
   the current scene. **No words in the picture while it plays**: the user wants only
   the subtitles (2026-11-12) — no sky labels, no gold quotes, no words in bubbles (the renderer hides labels and
   quotes unless beats set `SKY_WORDS` / `QUOTES = True`, which needs the user's request). The opening title card
   (cover title) stays. Tell each shot with props, actions, light and the camera instead.
   Make it alive — use these wherever the script allows (the user wants the best video code can make):
   - station options: `glow=True` or `(r,g,b)` for anything that gives light (fire, screen, lamp, open door),
     `flicker=True` for fire; `smoke=True` (or the height share it rises from) for fire, pots, coffee;
     `sway=True` for trees and plants; `taken=<s>` to make a prop vanish when the robot picks it up;
   - beat `hold=(prop, height, from_s)` puts a prop in the robot's hand (pair it with `taken` and a pose that
     bends down first, e.g. `lambda lt, d: BEND if lt < 0.8 else LIFT`); put the prop right in front of the
     robot (station x about 0.44);
   - the default camera is a steady full shot; sentence-level cuts do not trigger frequent zooms or angle changes. Set `STEADY_CAMERA = False` only when a specific episode needs deliberate camera movement;
   - keep the SVG diagram in a narrow upper-right portrait band, with no automatic left/right flipping; show at most two relevant labels and let it fade outside keyword windows;
   - entering and leaving the frame: `enter=True` with a long `walk` (3.5–4 s, only on shots whose narration is
     long enough) makes the camera wait at the mark while the robot walks in from the left; `leave=<s>` makes
     it walk off to the right for the last s of the shot (pair a leave with an enter on the next shot: a cut);
   - camera angles (sparingly): `angle=` shows another view of the robot on a still shot (no walk, no
     enter/leave, no hold): `"low"` (looking up: resolve; tilts to more sky), `"over_shoulder"` (past the back
     of its head at what it faces), `"back"`, `"three_quarter"`, `"high"`. **At most two per film**, on the
     strongest lines — the user found more unnatural (2026-11-12); they dissolve in and out over 0.7 s;
   - still shots need something moving: `drift="leaves"` or `"paper"` blows a few across the frame; the colour
     night passes blurred grass in front of the lens on longer walks only (≥ ~0.2 frame widths, every other
     one): it comes in at the right edge and leaves at the left within the walk, never fades (automatic);
   - (only if an episode turns SKY_WORDS on) sky words via `fx.label` stay fixed on screen while the camera moves; draw anything that belongs to them
     (a strike-through, an arrow between two labels) inside `with fx.screen_space(cr):`, and measure labels
     with `fx.label_width`. Things standing in the world (bubbles over the robot, effects at a prop) are
     drawn normally and move with the camera.
   - keep the series identity stable: use the checked-in robot side/front/angle assets, declare exactly nine
     unique `PROPS` names in the same order as the generated props sheet, and set `SOLID_PROPS = True` for the
     colour-night series. The renderer validates this contract before spending time on a full render.
   - for a long shot, use a timed `actions` list instead of one static pose, for example
     `actions=[{"pose": "think", "duration": 2}, {"pose": "point", "duration": 3},
     {"pose": "look_up", "duration": 2}]`. Named poses include standard poses (`stand`, `think`, `look_up`, `point`,
     `shrug`, `read`, `bow`, `hold`, `wave`, `work`) and 5 expressive emotional poses (`reflect` [沉思], `heart` [抚心],
     `breathe` [呼吸仰望], `reach` [探寻], `cross_arms` [抱胸]); old pose dictionaries and callables remain supported.
     `shotlist` warns when a shot is longer than 14 seconds without a timed action sequence, so split it or add
     micro-actions before rendering.
   - The default world is `"color"` (the user's favourite night in colour: navy sky, soft lit clouds, green hills);
     `WORLD = "dusk"` is an optional warm twilight atmosphere when explicitly requested. Always keep `WORLD_DECORATION = "default"`
     to ensure full scenic layers (mountains, pine hills, moon crescent, soft clouds) are rendered without being stripped.
   - **Below-the-Moon Continuous Manim Sky Stage (default for BOTH `zh` and `en`)**:
     - By default (`MANIM_AUTO = True`), `robotfilm.manim_selector.prepare_sky_overlay()` automatically generates and caches a full-length transparent `1000×600` Manim sky animation (`AutoSkyExplain`) placed cleanly below the moon (`x=40, y=385`, above the hills/robot) for both Chinese and English videos, synced to `timeline*.json` and `storyboard.json`.
     - For flagship episodes, write bespoke narrative Manim sky scenes (`robot2/manim_sky_zh.py` and `robot2/manim_sky_en.py`, `1000×600`, `frame_width=10.0, frame_height=6.0`, `30fps`, `transparent=True`, frosted midnight glass stage `#091126` @ 0.54 opacity, semantic coral `#FF5A6E` / mint `#34E8B8` / gold `#FFD166` palette, `Noto Sans CJK SC` bold typography, synced via `sync_to(t)` to exact `timeline*.json` timestamps) and wire them in `beats.py` via `MANIM_SKY_OVERLAY = {"zh": {...}, "en": {...}}`.
     - **Always keep `COVER_TITLE = True`** (default): `robot_story.py` keeps the opening golden cover title + subtitle completely unobstructed on `cover*_portrait.png` (and the embedded MP4 artwork), then smoothly crossfades into the Manim sky stage right as narration begins after `LEAD_IN` — never disable `COVER_TITLE`.
   - The rendering pipeline automatically scales to all CPU cores (adaptive multiprocessing) and uses zero-copy
     `memoryview` direct streaming into FFmpeg for maximum throughput and zero GC pauses.
   - `SUBTITLE_PANEL = True` is the default for new colour-night episodes. This adds a soft
     translucent subtitle panel while preserving keyword highlighting; old episodes without the flag keep their
     original subtitle pixels for reproducibility.
   - when the story has more than one person, declare `ACTORS = {name: {offset, scale, flip, accent}}` and add
     per-shot `actors={name: {pose/actions, offset, move, visible, hold}}` commands. `offset` is the actor's
     position relative to the lead robot in the world; use `move=True` and `walk=True` (or an action with
     `{"walk": True, "duration": ...}`) when the actor walks with the lead, not a screen-fixed x coordinate.
     Keep `flip=False` for actors walking in the same forward direction as the lead. The lead robot remains the default actor; secondary actors use the same checked-in
     robot puppet with independent position, pose, scale, flip and accent. Put an interaction prop in the actual
     actor's `hold`, never on the lead by default.
     Do not represent a named speaking person only as a prop when the story depends on their interaction.
   - keep the source as `script_zh.txt`; any Chinese polish goes to `script_zh_adapted.txt` and is not rendered
     unless explicitly enabled. If the visual plan declares semantic prop roles, beats must add
     `PROP_ROLES = {prop: role}`; the pre-render check stops when a role has no real station in its planned shot.
4. **Shot list, check sheets, then render.** `.venv/bin/python -m robotfilm.shotlist <folder>` writes
   `robot2/review/shotlist.md` (size, camera, what moves, cut or continuous, per shot) and prints warnings:
   fix every "nothing moves" and "three … in a row" in beats.py before rendering.
   `.venv/bin/python -m robotfilm.robot_story <folder> --sheet` (seconds) writes
   `robot2/review/sheet_*.png`: look at both, fix overlaps / props piling up / unreadable labels, repeat. After the
   voice is done: `.venv/bin/python -m robotfilm.robot_story <folder>` in the background (~3–4 min). Extract a few
   frames with ffmpeg and look at them. The colour night is the default; `--world robot` gives the original
   black-and-white world (then draw white line props with `robotfilm/examples/讨论即开发_道具图提示词.txt`, the last
   such sheet as reference, and no `SOLID_PROPS`), `--world story` the 「一笔」 forested world.
5. **Report** as in 2S steps 4–6 (qa items, script files, videos, publishing overview and topics), and say plainly that you only looked at
   frames: whether the motion looks natural is for the user to judge.

### Robot SVG diagrams (default for Robot style)

For Robot videos, the SVG diagram layer is on by default in code; no flag is needed.
The existing storyboard's scene meaning,
highlights and quotes are converted into a small diagram plan. Repository SVG
stroke paths are revealed progressively for icons, arrows, cycles and trends;
long shots also receive a restrained internal camera focus change. This is an
overlay layer and does not replace the Robot, road, narration or subtitles.
Unrelated station props are hidden in this mode unless `SVG_PROPS` explicitly
allows them. Review generated frames for overlap before delivery. Each run also writes `run_manifest.json` with
hashes for the source, storyboard, beats, prop sheet, diagram plan, renderer parameters, and outputs; reuse those
locked artifacts when reproducibility matters.

## 2S. Story style (legacy: 线条人 / 一笔, only when explicitly asked)

The line-art story renderer is frozen. Use it only when the user says 线条人 / 一笔 / 原来的故事版.
`<vagent>/story/README.md` has the storyboard format. Flow: `python -m story.render <folder> --draft` →
user confirms → `python -m story.render <folder>`. It writes `story_portrait.mp4` /
`story_en_landscape.mp4`, `qa*.md`, contact sheets and covers. The robot path still imports this module for
narration and timing: do not change it for robot work.

## 2W. Whiteboard style (removed)

There is no `--style whiteboard` in the code. Do not offer or run it.

## 2C. Classic style (legacy: 原来的风格 / 信息图 / 经典版, only when explicitly asked)

The classic `vagent run` pipeline is frozen. Use it only when the user explicitly asks for 原来的风格 /
信息图 / 经典版. Run `<vagent>/.venv/bin/vagent run <file>` and report by exit code: 0 = read `report.md`
and give the 🔴/🟡 items, durations and file paths; 3 = read `questions.md`, explain the choices and rerun;
other = read the last `run.log.jsonl` entry and explain.

## 3. Tidy the folder (all styles)

The final episode folder keeps only the language-routed script texts, the phone-native portrait videos, and
`publish_notes.md` (Chinese source: `script_zh.txt` + `script_en.txt` + Chinese/English videos; English source:
`script_en.txt` + English video). `publish_notes.md` contains key quote(s), theme, overview, and topics/hashtags.
After a successful `$make-video` render and QA, run the cleanup automatically; all other files go to the system Trash.

- if a rerender is needed, restore the episode from Trash or rerun the script; do not leave production artifacts in the final folder;
- at the start of a new /make-video, tidy every earlier episode folder that still holds extra files.

```bash
python3 "<this skill's base directory>/clean_output.py" <vagent>/output --go       # keep only publishable deliverables; move all other files to Trash
```

Report paths accordingly: after tidying, the videos sit at `<folder>/robot2_portrait.mp4` etc., not in `robot2/`.

## Rules

- Do not change the script's core points. In the story style the narration is the script word for word;
  in the classic style the tool may make light Chinese edits for smooth narration and lists every one in
  `report.md`; point them out.
- Numbers in the visuals come only from the script; never add data.
- Do not publish, upload, or fill in any platform form, even if asked in passing: give the user the
  files and the publish notes to post themselves.
- For many scripts at once in the classic style, suggest the inbox instead: drop `.txt` / `.md` files into
  `<vagent>/inbox/` and run `<vagent>/.venv/bin/vagent watch` (status in `inbox/STATUS.md`).
