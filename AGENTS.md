# Vagent Video Production Contract (Codex / Claude / Antigravity)

All agents producing videos in `/Users/luzhongliang/vagent` MUST follow `skill/make-video/SKILL.md`. Use **`ACTOR = "real_pip"`** for new solo knowledge videos. The Chinese edition keeps the real presenter visible throughout. The English edition uses full-width centered captions with no presenter. Follow [real presenter production](docs/real-pip.md) for setup, review and local MuseTalk lip sync. Preserve explicit stage or voice choices and archived projects.

## Independent creative review

For new productions, define the intended audience effect and the most important visible outcome. Use Studio `proposal` with that goal to retrieve relevant experience. Compare the original and a viable alternative on audience comprehension, staging, framing, timing and the cost of changing tools. Use `cycle` to inspect automatic review or `evolve` for a specific goal and shot. Check the actual frames and listen to the cut before recommending a version. Explain what is gained and lost and which evidence supports the choice. Preserve the established series style and the existing delivery checks. AI opinions and technical results have separate provenance. Reserve Studio `feedback` for an explicit user opinion. See [Studio review](docs/studio-desk.md).

## Review new releases

Follow [video review](docs/video-review.md) for each new language edition. For widescreen series, review the current preview with the production mix before full rendering. Check the exact final MP4 with sound twice in succession before delivery. Use actual local observations or an authorized audiovisual provider. Keep unapproved cuts in the editable project, including when a provider is unavailable. Leave historical deliveries alone.

## Local delivery for all finished videos

Follow section 3 of `skill/make-video/SKILL.md` for each finished episode, including translated editions and redubs. After both editions pass review, place `中文版.mp4`, `英文版.mp4` and one bilingual `发布文案.md` directly in one episode folder under `output/视频成品`. Put the Chinese copy first and the English copy second. Use APFS copy-on-write clones when available. Move standalone Robot/Dialogue/GRACE/Story projects into `output/制作工程` (no duplicate third copy), while keeping Animation-Studio and series-queue projects in their working paths. When the workflow has no built-in delivery step, run `.venv/bin/python skill/make-video/clean_output.py <project> --go` for this project only. Never bulk-clean earlier work or drop a whole build directory.

## Solo knowledge narration

New projects set `REAL_PIP["presence"] = {"zh": "always", "en": "off"}`. For Chinese, clone the local 03 voice and keep the lower-left inset from `presenter_46s_v1` visible from the first frame through the last, including pauses. Ignore `hide` in this mode. Use `REAL_PIP["background"] = "alpine_lake"` for the animated lake from the second knowledge episode. Stage original illustrations for each new script. Set `REAL_PIP["lip_sync"] = {"zh": "musetalk", "en": "off"}`. Drive every Chinese frame from the local narration with MuseTalk, including pauses. Confirm that all frames were processed. For English, use local Kokoro `am_michael` and leave the presenter pack unloaded. Verify the finished MP4s at phone size and follow the robot delivery workflow under `vagent/output`. Keep the earlier 90% visibility rule for `cutaways` and projects without a `presence` setting. Do not upload private media, change speakers silently or apply this voice to other series.

## Explicit robot narration

For a requested robot host, use the original 《机器人如何学会做饭》 narrator. Both languages use Doubao 渊博小叔 2.0 (`seed-tts-2.0`, `zh_male_yuanboxiaoshu_uranus_bigtts`, speech rate `-6`), with separate conversational directions in `src/vagent/tts/doubao.py`. Keep `robot2/beats.py` in place before running `story.render --stills --tts final`. Only narration text and delivery directions go to Speech CLI for synthesis. Check the free allowance and stop on failure. Never fall back to a personal voice or reuse clone tracks unless the user explicitly requests that voice. Review both languages for pacing, transitions, pronunciation and subtitle timing before rendering.

## VAgent Animation Studio

For each new 《荒野之心》 episode, default to separate Chinese and English widescreen editions. Keep the established Chinese cast. Use **local Kokoro only** for all English narration and dialogue. After both reviews, deliver `中文版.mp4`, `英文版.mp4` and one bilingual `发布文案.md` together in the episode folder. Follow the [series language and delivery guide](docs/wild-adventure.md) for both editions.

For widescreen series, follow [resume and shot repair](docs/series-cache.md). Restart the original series command after an interruption. Keep local fixes on their intended shots, check cache usage before trimming, and repeat the required reviews for changed picture or sound.

For original animated series, default to the approved local Blender Cycles Cinema workflow in [series direction](docs/series-direction.md). Preserve the visual identity and spend the next iteration on the script, staging, timing and cuts. 《卷卷照相馆》 follows the revised E05 3D studio cut at 1280×720 / 24 fps. 《荒野之心》 follows S01E01 Cinema at 1280×720 / 30 fps. Reuse the corresponding cast, groom, lighting and finishing references. Keep legacy formats for explicitly requested editions. New episodes require their own choreography.

For Curly, choose a clear promise before pitching. A thin premise calls for absurd, escalating physical comedy with a visible payoff. A story calls for an unmistakable want, obstacle, choice and consequence acted out on screen. Show the cause, full movement, contact and reaction. Match each cut to a visible consequence, eyeline or object. Watch the animatic muted. Rewrite or restage unclear beats and flat gags before final rendering. Never treat a structural check as evidence of a laugh.

For each Curly Cinema episode, including batch requests, follow [whole-episode review](docs/curly-editorial.md). Compare two different story outcomes before animation. Run `animation editorial PROJECT --ai` on the complete board. Resolve a weak story by revising it. Record what an independent reviewer saw in the silent preview and heard and saw in the final cut with `--stage preview` and `--stage final`. The production agents handle these reviews. Preserve earlier criticism. A short edition needs an explicit user request.

Deliver every 《卷卷照相馆》 episode with a reviewed `publish_notes.md` beside its final MP4. Tailor Chinese Douyin and Xiaohongshu posts and English YouTube metadata to the actual cut. Follow [the episode release guide](docs/animation-studio.md). Keep animatic drafts separate. Preparing copy never authorizes uploading.

For full 3D animated stories, use the separate `vagent animation` workflow in [docs/animation-studio.md](docs/animation-studio.md). Keep each project under `output/Animation-Studio/`, preserve its editable files, and refresh the library after rendering. Keep robot-specific instructions scoped to robot editions. Keep explicit Route B dialogue requests on their existing path.

## Explicit Cycles robot productions only

1. **Keep the scaffold's Cycles stage** in `robot2/beats.py`. Start with 4.5 seconds of stone skipping (five skips) and glide into the presentation on the same ray-traced lakeside pier. Keep the full-episode Cycles settings, lip sync, semantic gestures and frameless sky overlays.
   ```python
   ACTOR = "cycles_lakeside"
   MANIM_SKY_FRAMELESS = True
   PROPS = []
   SOLID_PROPS = False
   MACHINE = None
   SVG_DIAGRAMS = False
   SVG_PROPS = []
   MANIM_AUTO = False
   ```
2. Choose `--actor cycles_lakeside` at scaffold time and use the saved actor for QA and render. Only use `--actor three3d`, `--actor 2d` or `--render-mode cairo` when the user explicitly requests that legacy style. When reusing an episode, carry over narration and artwork without copying its old stage configuration. Verify the final video at the opening, camera transition and speaking segment. If Cycles fails, diagnose the failure and never silently substitute a legacy stage.
3. **Always run from `/Users/luzhongliang/vagent`** (not older clones such as `vagent-agent-worker` or nested worktrees).
4. **Always include bespoke `robot2/manim_sky_zh.py` and `robot2/manim_sky_en.py`** (`MANIM_AUTO = False`) using `robotfilm.manim_kit`, verified via `--qa-frames` with `degraded: false` before full 30fps render.
5. **Fast autonomous entry point**:
   - Full autonomous robot production uses `.venv/bin/vagent episode scaffold <script> --actor cycles_lakeside --auto`
   - Or manual step-by-step: `vagent episode scaffold` → refine `storyboard.json` + `manim_sky_*.py` → `story.render --stills --tts final` → `robot_story --qa-frames` → `robot_story` (auto-generates `derivatives/` highlight clip + 2 CTR covers) → `skill/make-video/clean_output.py <folder> --go`.
6. **Never upload, publish, or push to remote** unless explicitly asked.
