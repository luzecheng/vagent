# Single-speaker knowledge videos

Default route for all single-speaker knowledge, commentary, and news scripts. Do not stop for storyboard confirmation when the user asks to produce a video directly.

## 1. Default personal presenter

Use `ACTOR = "real_pip"`, `presenter_voice = {"zh": "personal_clone", "en": "kokoro"}` and `REAL_PIP["presence"] = {"zh": "always", "en": "off"}` for new solo lessons. Read [the local production guide](../../../docs/real-pip.md). Use the content and timing workflow in sections 2 and 3, start the main visual immediately and skip robot-specific setup and motion. Place `中文版.mp4`, `英文版.mp4` and one bilingual `发布文案.md` directly in the same episode folder. Put Chinese copy first.

- Check the Chinese MP4 at phone size. Listen for the owner's cloned voice and verify that the lower-left inset stays visible from the first frame through the last. The `always` mode ignores `hide`. Use `REAL_PIP["background"] = "alpine_lake"` for the animated lake from the second knowledge episode. Stage original illustrations for each new script. Set `REAL_PIP["lip_sync"] = {"zh": "musetalk", "en": "off"}`. Confirm that the Chinese render report counts every frame as visible and processed by MuseTalk, including pauses.
- Check the English MP4 separately. Listen for local Kokoro and verify that the captions are centered across the full width. The `off` mode skips the presenter pack entirely. No face, circular frame or reserved space should appear.
- Projects with `presence = "cutaways"` or no `presence` field retain the earlier 90% visibility rule. Use `hide` only in this mode.

### Illustrated lesson layout

Use the two-hour production episode as the visual reference. Compose at 1080×1920 and 25 fps. Put the action above the caption band, use short cream headings with a warm red accent, and change illustrations with the narration. Time each language to its own speech. Keep subtle lake movement through pauses. `robotfilm.real_pip_lake.paint(seconds)` provides a fresh RGB canvas for bespoke full-height stages. The renderer adds the lake automatically behind shorter stages. For complete portrait artwork, include scenery in the artwork once. Do not reuse the earlier episode’s script or drawings as a substitute for the new storyboard.

### Explicit robot host only

The following Cycles and Doubao settings apply when the user requests the robot host.

- **Stage engine (`ACTOR = "cycles_lakeside"`)**: 100% Full-Episode Blender Cycles Lakeside Cinema via `robotfilm/blender_cycles_episode.py` (4.5s 5-skip stone-skipping hook → smooth glide onto the cedar pier → audio-driven OLED lip-sync & 22-DOF semantic acting). `vagent episode scaffold --actor cycles_lakeside` emits this stage. do not strip them or revert to Three.js unless the user explicitly asks (`--actor three3d`).
- **No 9-grid ground props**: Keep `PROPS = []`, `SOLID_PROPS = False`, `MACHINE = None`, `SVG_DIAGRAMS = False`, `SVG_PROPS = []`. Never generate `道具图_v1.png` or add `stations`/`hold` entries.
- **Frameless transparent Sky Stage (both `zh` and `en`)**:
  - Canvas: `1000×560` at `x=40, y=265`, `fps=20` (`MANIM_SKY_FRAMELESS = True`, `MANIM_AUTO = False`). Clears the WeChat Channels top bar while staying above the robot.
  - **Zero gray box / backdrop card**: Omit `fade_in_panel(...)` or pass `style="frameless"`. Use `crisp_txt` from `robotfilm.manim_kit` for dark-halo text legibility over dusk sky.
  - Enter Act 1 at `t >= 5.95s` (timeline time, right after the 4.5s hook + title finish).
  - Keep `COVER_TITLE = True`, `KINETIC_CAPTIONS = False`, `SUBTITLE_PANEL = False`, `SKY_WORDS = False`, `QUOTES = False`.
- **Narration & Audio (Locked)**:
  - Production TTS (`story.render <folder> --stills --tts final`): Doubao 渊博小叔 2.0 (`seed-tts-2.0`, `zh_male_yuanboxiaoshu_uranus_bigtts`, rate `-6`, 24 kHz mono WAV + timestamps, presets in `src/vagent/tts/doubao.py`).
  - Fast draft preview only: `--tts fast` (local Kokoro `v1.1-zh` `zm_010`). Always re-run `--tts final` before producing the final Chinese MP4.
  - Check free speech allowance before uncached Doubao calls; stop on failure. Never switch to a personal voice or reuse old clone tracks unless explicitly asked.
  - Keep `BROADCAST_VOICE_POLISH = True`, `MICRO_SFX = True`, `BREATH_VACUUM = True`, `ROOM_TONE = False`, and **never enable background music** (`audio.music: false`, never `AMBIENT_MUSIC = True`). Never bypass `vagent.audio.mix` (`48 kHz` stereo, `-16.0 LUFS`).
  - **Title boundary**: If shot 1 speaks a title line, end shot 1's `narration` with `\n` or sentence-ending punctuation so `story/narrate.py` never glues the title onto the first body sentence.

## 2. Visual & Sky-Stage Craft Standard

### Choose the Right Sky Engine
- **Manim (`robot2/manim_sky_<lang>.py`, `SkyExplainFull`)**: Science, physics, cryptography, algorithms, math curves, causal/game-theory mechanisms, and hand-drawn vector fable characters.
- **HTML5 + GSAP (`robotfilm.hf_kit.HFStageBuilder` → `robot2/hf_sky_<lang>.html`, wired via `SKY_OVERLAY` with `"engine": "hyperframes"`)**: Finance/KPI dashboards, Vox/NYT news highlighter spotlights, macOS code/terminal demos, social/product UI mockups, AE/LottieFiles animations (`act_lottie_spotlight`), roadmaps, and glass compares.

### Dynamic Mechanism-First Rules (80/20)
- **No static text-card slideshows**: At least **80% of body acts** must be living, domain-native animated visual mechanisms (particles/waves/curves racing, fulcrums tipping, shields deflecting, flywheels orbiting, pipelines lighting up, icebergs revealing). Reserve `build_spotlight_quote` / `act_closing_quote` for **at most 1 closing act**. Set `"layout_mode": "sky_stage"` on core mechanism shots.
- **No label slapping**: Do not paste topic words onto generic shapes; if hiding the text makes the geometry meaningless, build a domain-native mechanism instead.
- **Fables & physical stories**: When an act depicts concrete characters, animals, or natural scenes (e.g., a bird in wind, an owl on a branch), hand-craft bespoke Manim vector animation within safe bounds (`x ∈ [-4.2, +4.2], y ∈ [-2.1, +2.0]`, zero Pango calls inside `always_redraw`) rather than flattening it into business bars.
- **Sustained acts & motion hygiene**:
  - Group related shots into **4–7 sustained acts** synced to `timeline*.json` via `sync_to(t)`; never flash a new card every 2 seconds or leave the sky empty for `> 1.5s` between acts.
  - Compose from `robotfilm.manim_kit` (inspect `robotfilm/manim_kit.py` for exact builder signatures) instead of hand-coding raw offsets. Key motif families:
    - Curves & compounding: `build_dual_curve_data`, `build_shock_yield_curve`, `build_rolling_snowball`, `build_layer_sprout`
    - Causal / loops / filters: `build_flywheel_loop`, `build_causal_loop`, `build_three_step_loop`, `build_particle_sieve`, `build_selective_filter`
    - Misconception & structure: `build_cursor_correction`, `build_spatial_reflow_checklist`, `build_branching_tree`, `build_iceberg_reveal`, `build_balance_fulcrum`, `build_breaking_ceiling`
    - STEM / crypto: `build_one_way_trapdoor`, `build_quantum_interference`, `build_qkd_eavesdrop`, `build_lattice_shield`, `build_pipeline_stages`
  - Use spring easing (`spring_out`, `snappy_spring`, `bouncy_spring`, `gentle_spring`) and alternate inter-act transitions (`slide_cut`, `zoom_through`, `wipe_reveal`, `slide_out_act`, `dive_out_act`).
  - Always pass Manim vectors (`UP * 0.2`, `RIGHT * 0.28`, `np.array(...)`) — never bare Python lists — to `FadeIn`/`FadeOut`.

## 3. Step-by-Step Production Flow

Invoke `.venv/bin/vagent` and `.venv/bin/python` as clean standalone commands (no inline env vars, no `&&`/`;`/redirections).

1. **Scaffold & Storyboard**:
   ```bash
   .venv/bin/vagent episode scaffold <script_file> --out output/YYYY-MM-DD_<short-name>
   ```
   - One-command autonomous alternative: `.venv/bin/vagent episode scaffold <script_file> --auto`.
   - When the hook is weak (`STOP < 14`), `scaffold` writes 3 zero-fabrication options to `hook_options.md` while keeping the verbatim source active (`--hook 1|2|3` or `vagent episode select-hook` if viral hooks are requested).
   - Refine `storyboard.json`: short punchy shots (10–20 Chinese chars / 6–16 English words, ~2.5–4.5s), conversational spoken-English `narration_en` (saved to `script_en.txt`), cover fields, and diagram metadata.
   - Run `.venv/bin/vagent episode check <folder> --phase pre-tts` and fix all 🔴 errors and `SB011` translationese warnings.
   - If `agy` is available, run semantic pre-TTS review: `.venv/bin/vagent review <folder> --lang zh --out robot2/review/antigravity_review_zh.json` (and `--lang en`).

2. **Synthesize Voice & Timing**:
   ```bash
   .venv/bin/python -m story.render <folder> --stills --tts final
   ```
   - Inspect `qa*.md`, `timeline*.json`, and `build/speaker_final_zh.json` (if present) for voice identity, pacing, pauses, and pronunciation. Repair flagged lines before rendering.

3. **Route Acts & Author Sky Scripts**:
   ```bash
   .venv/bin/vagent route <folder> --lang zh --check-tools
   ```
   - Read exact timestamps from `timeline.json` / `timeline_en.json` and author `robot2/manim_sky_zh.py` and `robot2/manim_sky_en.py` (or use `vagent.episode.director.generate_manim_sky_script` and refine). Preserve authored scripts.
   - Cycles presenter auto-directs gestures from narration & prosody (`auto_motion` on by default). Preview with `.venv/bin/vagent motion preview <folder> --lang zh`. For requested robot dances, see [Pulse Steps](../../../docs/robot-motions.md) (`vagent motion list` / `vagent motion plan`).
   - Optional editorial plugins in `beats.py`: `EVIDENCE_CARDS` (Vox-style grounded excerpts) and `HERO_BROLL` (2.5–5.0s zero-text GenAI hook slots, max 2/episode).

4. **Pre-Render QA Frames & Final Render**:
   ```bash
   .venv/bin/vagent episode check <folder> --phase pre-render
   .venv/bin/python -m robotfilm.shotlist <folder>
   .venv/bin/python -m robotfilm.robot_story <folder> --qa-frames
   ```
   - **Visually inspect `robot2/review/qa_frames_<lang>/*.png`** and fix any clipping, crowding, or degraded sky overlay while iteration takes ~15s. (Optional live scrubber: `.venv/bin/vagent studio preview <folder> --lang zh`.)
   - Run full render:
     ```bash
     .venv/bin/python -m robotfilm.robot_story <folder>
     ```
     (Pass `--skip-antigravity` only when skipping Antigravity review.)
   - Confirm `robot2/review/sky_recovery_<lang>.json` reports `"degraded": false`.
   - Run the native full-MP4 audio+video watch-fix-rewatch loop (automatically invoked inside `vagent episode scaffold --auto` before delivery; run manually after manual renders):
     ```bash
     .venv/bin/vagent video-review <folder> --lang zh --auto-fix
     ```
     (Add `--lang en` for English; add `--agent-fix` to allow scoped script edits when deterministic flag repairs are not enough; override backend with `--provider agy|gemini|openai`). It watches the complete MP4 with audio, outputs `timestamp + problem + fix`, repairs & re-renders top flaws, and requires 2 consecutive clean passes.

5. **Publish Notes & Local Delivery**:
   - Write/review `publish_notes.md` (or `publish_notes_zh.md` + `publish_notes_en.md`) and run `clean_output.py "$project" --go` per `SKILL.md` Section 3.
   - Report QA findings, script paths, and the delivered paths under `output/视频成品/`. State plainly that you inspected extracted frames (motion smoothness is for the user to judge).
