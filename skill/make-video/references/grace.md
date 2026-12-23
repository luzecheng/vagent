# `～GRACE` Style (Opt-In: HyperFrames + HFKit Editorial)

Use **only** when the user explicitly requests `～GRACE`, `~GRACE`, or `GRACE`. Never override the default Robot style unless asked.

Shares Vagent's voiceover, verbatim script check, `publish_notes.md`, and `clean_output.py` delivery while rendering full-screen `1080×1920` editorial motion via `grace/bridge.py` (`HyperFrames + HFKit`).

## Workflow

1. **Storyboard & Voiceover**:
   - Save `script_zh.txt` / `script_en.txt`, author `storyboard.json` grouped into 4–6 clean `act` names, pass `.venv/bin/vagent episode check <folder> --phase pre-tts`, and run `.venv/bin/python -m story.render <folder> --stills` to synthesize `build/voice*.wav` and `timeline*.json`.

2. **Scaffold `grace_<lang>/`**:
   ```bash
   .venv/bin/python -m grace.bridge scaffold <folder> --lang zh
   ```
   (Add `--lang en` for Chinese source scripts.) Copies bundled `gsap.min.js`, `hf-motion-kit.{js,css}`, local SFX, `voice.wav`, Whisper-synced captions, and `acts_timing.json`.

3. **Author Bespoke `1080×1920` Editorial Scenes (`HFKit`)**:
   - **Safe zone**: Keep readable text inside `x ∈ [120, 888]` above `y=840`, narrowing to `x ≤ 780` below `y=840`, `y ∈ [288, 1248]`, effective font size `≥ 28px`.
   - **Fonts & determinism**: Bundled fonts only (`Inter`, `Outfit`, `JetBrains Mono` + generic `sans-serif`; never name `"PingFang SC"` in CSS). Use deterministic GSAP `fromTo` (`immediateRender: false` on repeated targets) and `data-hold` on closing holds `> 3s`.
   - **Anti-freeze rule**: Choreograph motion across the full duration of every act using `acts_timing.json`; never finish all tweens in 2s and freeze a 10–30s scene.
   - **Tonal rhythm & craft**: Alternate at least 3 surfaces (`hf-surface-paper`, white grid / `hf-surface-dots`, twilight / `hf-surface-dark-grid`) with `HFKit.seamBlurExit` between acts. Use at least 3 distinct `window.HFKit` modules (`editorialClipReveal`, `comboBarTrendChart`, `branchingTreeReveal`, `cursorCorrectionBeat`, `spatialReflowStage`) and 5–10 local `<audio>` SFX (`assets/sfx/{pop,click,whoosh-short,chime,impact-bass-1}.mp3`, `data-volume="0.20"`–`"0.25"`). Never place decorative strokes over readable text.

4. **7-Gate Check, Visual QA & Render**:
   ```bash
   .venv/bin/python -m grace.bridge check <folder> --lang zh
   .venv/bin/python -m grace.bridge snapshot <folder> --lang zh --at <key_seconds>
   .venv/bin/python -m grace.bridge render <folder> --lang zh
   ```
   - Fix all check findings until `ok: True` (`0 errors, 0 warnings`). Inspect snapshot PNGs visually before rendering.
   - Optional preview: `.venv/bin/python -m grace.bridge preview <folder> --lang zh` (stop with `--stop`).
   - Outputs `<folder>/grace_portrait.mp4` (`grace_en_portrait.mp4` for English). Finish via `SKILL.md` Section 3 (use explicit `--zh`/`--en` and `--label` if comparing Robot and GRACE editions).
