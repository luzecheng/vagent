# Vagent Video Production Contract (Codex / Claude / Antigravity)

All agents producing videos in `/Users/luzhongliang/vagent` MUST follow `skill/make-video/SKILL.md` and use the upgraded **Fast3D Full 3D Midnight Stage + Ceramic-White Commercial IP Robot** pipeline by default.

## VAgent Animation Studio

For each Curly Cinema episode, including batch requests, follow [whole-episode review](docs/curly-editorial.md). Compare two different story outcomes before animation. Run `animation editorial PROJECT --ai` on the complete board. Resolve a weak story by revising it. Record what an independent reviewer saw in the silent preview and heard and saw in the final cut with `--stage preview` and `--stage final`. The production agents handle these reviews. Preserve earlier criticism. A short edition needs an explicit user request.

Deliver every 《卷卷照相馆》 episode with a reviewed `publish_notes.md` beside its final MP4. Tailor Chinese Douyin and Xiaohongshu posts and English YouTube metadata to the actual cut. Follow [the episode release guide](docs/animation-studio.md). Keep animatic drafts separate. Preparing copy never authorizes uploading.

For full 3D animated stories, use the separate `vagent animation` workflow in [docs/animation-studio.md](docs/animation-studio.md). Keep each project under `output/Animation-Studio/`, preserve its editable files, and refresh the library after rendering. The robot host, sky stage and robot-specific review and cleanup instructions below apply to knowledge videos only. Keep explicit Route B dialogue requests on their existing path.

## Locked Visual Defaults (NEVER revert to 2D Cairo unless explicitly requested)

1. **Always use Fast3D Full 3D Stage in `robot2/beats.py`**:
   ```python
   ACTOR = "three3d"
   THREE3D_FULL_STAGE = True
   THREE3D_STYLE = "stage"
   THREE3D_WALK_IN = True
   THREE3D_PACE = True
   THREE3D_CLOSEUPS = True
   PROPS = []
   SOLID_PROPS = False
   MACHINE = None
   SVG_DIAGRAMS = False
   SVG_PROPS = []
   MANIM_AUTO = False
   ```
2. **Never pass `--actor 2d` or `--render-mode cairo`** unless the user explicitly asks for the legacy 2D puppet or classic Cairo background.
3. **Always run from `/Users/luzhongliang/vagent`** (not older clones such as `vagent-agent-worker` or nested worktrees).
4. **Always include bespoke `robot2/manim_sky_zh.py` and `robot2/manim_sky_en.py`** (`MANIM_AUTO = False`) using `robotfilm.manim_kit`, verified via `--qa-frames` with `degraded: false` before full 30fps render.
5. **Fast autonomous entry point**:
   - Full autonomous 6-act bilingual production: `.venv/bin/vagent episode scaffold <script> --auto`
   - Or manual step-by-step: `vagent episode scaffold` → refine `storyboard.json` + `manim_sky_*.py` → `story.render --stills --tts final` → `robot_story --qa-frames` → `robot_story` (auto-generates `derivatives/` highlight clip + 2 CTR covers) → `skill/make-video/clean_output.py <folder> --go`.
6. **Never upload, publish, or push to remote** unless explicitly asked.
