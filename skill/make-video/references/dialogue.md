# Dialogue / Route B Hybrid (3D Storybook + Manim)

Use when the script is a two-character dialogue (e.g. `妈妈：` / `小明：` / `儿子：` or `Mom:` / `Son:`) and the user wants a portrait `1080×1920` story video without the Robot host.

Produces `dialogue_portrait.mp4` / `dialogue_en_portrait.mp4`, auto-stitching **Part 1 Three.js 3D Storybook** (3-worker WebGL + reusable `.glb` props in `three_robot/storybook_assets/`) → `xfade` → **Part 2 full-screen Manim explanation** (or pure Manim via `--mode manim`).

## Voice Presets (`--preset mom_son` Default)
- **Chinese**: Mom `cv2:mom` (`0.98x`, `seed=42`, prompt in `engines/prompts/mom.{wav,txt}`; pass `--tts kokoro` for fast Kokoro `zf_008` drafts) + Son `zf_001` (`1.06x`, `+2.2st`, auto-upgrading to `cv2:son` if `engines/prompts/son.{wav,txt}` exist).
- **English**: Mom `af_heart` (`0.94x`) + Son `am_liam` (`0.88x`, `0.0st`).

## Commands

1. **Inspect available `.glb` props and 3D room templates** (`bedroom_shadow`, `night_walk`, `study_desk`):
   ```bash
   .venv/bin/vagent dialogue assets
   ```
   Drop custom `.glb` props into `three_robot/storybook_assets/` and reference via `--hero-prop <file>.glb` (or `/storybook_assets/<file>.glb` inside an episode-local `storybook_3d.html`).

2. **Scaffold**:
   ```bash
   .venv/bin/vagent dialogue scaffold <script.md> --out output/<slug> --preset mom_son --mode hybrid --storybook bedroom_shadow --hero-prop toy_dino.glb --workers 3
   ```
   Optionally customize Part 2 Manim in `dialogue_manim_<lang>.py` or Part 1 in `storybook_3d.html`.

3. **Render & QA**:
   ```bash
   .venv/bin/vagent dialogue render output/<slug> --lang zh --workers 3
   ```
   - Inspect `<folder>/build/dialogue_qa_grid*.png` visually.
   - Review publishing copy and finish via `clean_output.py "$project" --go` per `SKILL.md` Section 3.
