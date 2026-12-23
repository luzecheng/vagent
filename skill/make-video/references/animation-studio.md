# VAgent Animation Studio (Full 3D Animated Stories)

Default route for original 3D animated stories and series (e.g. 《卷卷照相馆》, 《荒野之心》, or standalone 3D story animations), taking priority even when dialogue is present. Skip the robot host, Manim sky, and robot QA.

## 1. Reference Guides

For new procedural geometry, kinetic sculpture or abstract science-fiction shorts on macOS, use the [Metal workflow](../../../docs/metal-animation.md) when the shot design fits its primitives and keyframes. Author the requested shots in a new `vagent.metal/1` JSON board and supply a matching stereo mix. The bundled StarCore board is a technical example only. Keep existing Blender shows on their approved production route. Metal uses its own camera and lighting controls and the shared silent preview, audiovisual preflight and final delivery reviews.

Read the relevant guide before staging or rendering:
- General series direction & cinema look: [series-direction.md](../../../docs/series-direction.md)
- 《卷卷照相馆》 whole-episode editorial review: [curly-editorial.md](../../../docs/curly-editorial.md)
- 《荒野之心》 animal adventure workflow: [wild-adventure.md](../../../docs/wild-adventure.md)
- Physical action lessons & motion primitives: [production-lessons.md](../../../docs/production-lessons.md)
- Supported generic cast & scenes: [animation-studio.md](../../../docs/animation-studio.md)

## 2. Story & Direction Rules

- **Story development comes first** (even when the user only asks for a pitch):
  - Default to `gag` for a simple Curly premise (escalate the physical mistake and show the unexpected payoff). Use `--mode story` for a full plot (goal, obstacle, change of mind, consequence via direct action).
  - Describe who acts, what changes, path, contact point, and landed reaction. Revise weak beats before spending on final renders.
  - Check shot plans with `vagent animation direction PROJECT` and watch a silent preview with a concrete readback before rendering.
- **Physical actions & regressions**: Reuse existing motion primitives from [production-lessons.md](../../../docs/production-lessons.md). Verify delivered MP4s against their shot plan with `vagent animation checks PROJECT`. Keep test clips and final-cut evidence separate.

- **New scene / new episode Look-Dev lighting reference (mandatory when establishing a new scene or mood)**:
  - Lighting is hardest to describe in words. Before tuning Blender lights by hand, generate or register **one mood reference still** (`build/lookdev/mood_ref.png`) — **strictly as a lighting/color-temperature/DOF reference, NEVER loaded or warped as a 3D texture**:
    ```bash
    # At episode creation:
    .venv/bin/vagent animation series curly --episode N --out PROJECT --mood "warm late-afternoon window light, cool skylight bounce, shallow f/2.0 bokeh"
    # Or standalone / iteratively matching Blender Cycles to the mood still:
    .venv/bin/vagent animation lookdev PROJECT --mood "..." --render-compare --rounds 2 --activate
    ```
  - Inspect `build/lookdev/compare.jpg` (Left: `mood_ref.png` | Right: Blender Cycles render) to verify key light direction (`azimuth`/`elevation`), warm/cool Kelvin balance, rim separation, and optical DOF (`f-stop`) before committing to full renders. Use `--write-blend` to persist the matched rig into `scene.blend`.

## 3. Series-Specific Workflows

### 《卷卷照相馆》 (Curly Cinema)
- Start new episodes with `.venv/bin/vagent animation series curly --episode N --out PROJECT`.
- Match **《卷卷照相馆》 E05 3D revised**: native `1280×720` / `24 fps`, locked V2 felt cast (`output/Animation-Studio/Curly-V2/library`), warm studio lighting, wordless sound design.
- **Whole-episode editorial gate**: Compare two character decisions/endings, explain the cost of dropping the middle, and run `animation editorial PROJECT --ai` before staging. Treat ordinary continuations as full episodes (`--short-request` only if explicitly requested). Never extend holds to pad runtime.
- Review both silent preview and final cut with sound via `animation editorial PROJECT --stage preview|final --template` and `--submit FILE` using actual frame observations, and run `.venv/bin/vagent video-review PROJECT --lang zh` on the rendered MP4 to run the 2-pass full audio+video watch loop (`build/video_review_zh.md`). Preserve real user feedback separately.
- **Release copy**: Write episode-specific copy in `publish_copy.json` beside the video or in `src/vagent/animation/curly/posts.py`, then run `vagent animation notes PROJECT` and inspect `publish_notes.md` before delivery (distinct Douyin & Xiaohongshu Chinese titles/descriptions/hashtags, cover line, discussion question, and English YouTube title/description/tags/hashtags). Replace any generic fallback. Use `--draft` for animatics.

### 《荒野之心》 (WildHeart Cinema)
- Follow [wild-adventure.md](../../../docs/wild-adventure.md) using `vagent animation adventure` with the season manifest and numbered dialogue board.
- Match **《荒野之心》 S01E01 Cinema**: landscape `1280×720` / `30 fps`, forest/fur/armatures/water reference. Direct a separate `cinema.json` cut and preserve series continuity.
- Deliver Chinese and English editions by default. Use the Chinese adventure board for the Chinese cut. For standard Chinese Doubao voices, check free balance and send only narration text and delivery directions. Create a separate English project from the clean picture and use local Kokoro for all English narration and dialogue.
- Place the English project alongside the Chinese one with the suffix `-EN`. After both language reviews pass, finalize once to deliver `中文版.mp4`, `英文版.mp4` and one bilingual `发布文案.md` directly in the same episode folder.
- Retain `.blend` with `.pc2` caches and refresh the library. Visual look approval does not authorize producing the remaining season.

### Standalone Generic Three.js Story
```bash
.venv/bin/vagent animation scaffold <story.txt> --out output/Animation-Studio/<project> --auto
```
- Use one new folder per project and language; keep the requested language.
- Inspect `shots.jpg` and `review.json` (inferred voices, subtitle timing). For edits, run `animation preview` or `animation render` (optionally `--board <edited.json>`).

## 4. Packaging & Local Delivery

- Deliver MP4 with embedded artwork and a visible cover from frame zero.
- Keep the gallery JPEG in `build/`, editable `studio.html`, editable `.blend` scenes, external `.pc2` caches, and relative paths intact in `output/Animation-Studio/<project>`.
- Refresh the local gallery with `.venv/bin/vagent animation library`.
- Finish via `clean_output.py "$project" --go` per `SKILL.md` Section 3 (Animation-Studio projects remain in `output/Animation-Studio/` with zero-copy APFS clones delivered to `output/视频成品/`).
