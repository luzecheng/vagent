---
name: make-video
description: Turn a supplied script into a phone-native portrait video with local vagent. Use VAgent Animation Studio for full 3D animated stories. Automatically routes single-speaker knowledge/commentary scripts to the Robot pipeline and two-character dialogue story scripts (e.g. 妈妈：/小明： or Mom:/Son:) to the Route B Hybrid Dialogue pipeline (Three.js 3D Storybook + Manim), preserving Chinese and English script texts, videos, and publish overview/topics locally. Also supports ～GRACE, 「一笔」, and classic styles when explicitly requested. Use when the user invokes $make-video or asks to make / render / produce a video from a script (调用vagent、文稿做成视频、出片、做视频号视频).
---

# /make-video

Produce videos from one script with the local vagent tool. Everything stays on this computer:
never upload, post or publish anything, and never send the videos anywhere.

**Automatic script routing (default across all agents)**:
- **VAgent Animation Studio** → full-screen 3D animated stories (动画工作室、3D 故事动画、like Oliver and the little robot). This takes priority for story animation requests even when dialogue is present. Leave explicit Robot and Route B requests on their respective paths.
- **Single-speaker knowledge / commentary / news scripts** → **Robot (`ACTOR = "cycles_lakeside"`, hard-locked default)**: 100% Full-Episode Blender Cycles Lakeside Cinema (**4.5s stone-skipping hook → unbroken camera glide onto the exact same cedar lakeside pier → audio-driven OLED lip-sync, dynamic eye gaze & 22-DOF full-body semantic TED-talk acting synced to spoken subtitles, with non-persistent Cycles + automated black-water guard**) + **100% Frameless (`无灰框`, zero gray panel/box) transparent Manim sky animations (≥80% pure living motion diagrams, `y=265, 1000×560, fps=20` (clears WeChat Channels/视频号 top UI bar))** + anti-staccato bilingual ZH/EN voiceover. Legacy Three.js midnight road stage remains opt-in via `--actor three3d`.
- **Two-character dialogue story scripts** (lines prefixed with 2+ speaking roles such as `妈妈：` / `小明：` / `儿子：` or `Mom:` / `Son:`) → **Dialogue / Route B Hybrid** (dual-voice cast + Three.js 3D Storybook opening → `xfade` → full-screen Manim explanation, zero Robot host).
- **`～GRACE`** (`~GRACE` / `GRACE`), **Story** (`一笔`), and **Classic** (`经典版`) are opt-in/legacy: use them only when explicitly requested. Whiteboard has no code.

| Style | When | Output |
|---|---|---|
| **Robot** (default for monologue/knowledge scripts) | all single-speaker scripts, unless the user asks otherwise | **100% Full-Episode Blender Cycles Lakeside Cinema (`ACTOR = "cycles_lakeside"`, hard-locked default)** rendered via `robotfilm/blender_cycles_episode.py` as ONE unbroken raytraced shot with zero transition quality drop: **0–4.5s** ceramic-white IP robot on a weathered cedar lakeside pier executing the authentic split-lunge 5-skip stone-skipping hook + crystal splash droplets + dispersive ripples + bilingual floating kinetic title + synchronized water-skipping Foley SFX → **4.5s–end** smooth Steadicam glide onto the exact same cedar pier with live audio-RMS OLED visor lip-sync, natural blinking, expressive hand choreography, long golden sunset pier shadows, and velvety dusk upper sky; paired with **100% Frameless (`无灰框`, NO gray panel or rounded box!) transparent Manim sky animations** (`robot2/manim_sky_zh.py` & `manim_sky_en.py`, `1000×560` at `x=40, y=265, fps=20` (clears WeChat Channels/视频号 top UI bar while staying cleanly above the robot), **≥80% pure living visual motion diagrams**, using `crisp_txt` from `robotfilm.manim_kit`, text cards reserved strictly for rare closing golden quotes, entering cleanly after the 4.5s hook at `t >= 5.95s`), **NO 9-grid ground props** (`PROPS = []`), anti-staccato CosyVoice 2 (`cv2:me`, `1.05x`) + Kokoro English bilingual voiceover (`-16.0 LUFS`), and auto-generated `derivatives/`. One-command autonomous mode: `vagent episode scaffold <script> --auto`. Legacy Three.js stage remains available via `--actor three3d`, and legacy 2D puppet via `--actor 2d`. See **2R** |
| **`～GRACE`** (opt-in editorial engine) | only when the user explicitly asks for `～GRACE` / `~GRACE` / `GRACE` | full-screen `1080×1920` editorial/magazine explainer rendered via `hyperframes_stage` (`HyperFrames + HFKit`, `grace_portrait.mp4` / `grace_en_portrait.mp4`), sharing Vagent's exact CosyVoice 2 / Kokoro voiceover, `timeline*.json`, `publish_notes.md`, and `clean_output.py` tidying. See **2G** |
| **Dialogue / Route B Hybrid** (dual-role dialogue stories) | when the script is a two-character dialogue (e.g. `妈妈：` / `儿子：` / `Mom:` / `Son:`) or the user asks for 双角色对话 / 亲子故事 / 3D 绘本+Manim | portrait `1080×1920` dual-voice story video (`dialogue_portrait.mp4` / `dialogue_en_portrait.mp4`) auto-stitching **Part 1 Three.js 3D Storybook** (3-worker WebGL + reusable `.glb` prop library in `three_robot/storybook_assets/`) → smooth `xfade` → **Part 2 full-screen Manim explanation** (or pure Manim via `--mode manim`). See **2D** |
| **Story** (legacy, frozen) | only when the user explicitly asks for 线条人 / 一笔 / 原来的故事版 | line-art story animation; see the short note in **2S**. Do not offer it. |
| **Classic** (legacy, frozen) | only when the user explicitly asks for 原来的风格 / 信息图 / 经典版 | `zh_shipinhao.mp4`, `en_x_9x16.mp4`, covers, report; see **2C**. Do not offer it. |

## VAgent Animation Studio

For every Curly Cinema continuation, apply [whole-episode review](../../docs/curly-editorial.md) to each episode. Compare two different character decisions or endings, explain the cost of dropping the middle, and run `animation editorial PROJECT --ai` before staging. Treat ordinary continuations as full episodes. Use `--short-request` only for an explicit request for a short. Rewrite weak beats or bring independent evidence to review. Never extend holds to reach a target. The reviewing agents watch the current silent preview, then watch and listen to the finished cut. Use `animation editorial PROJECT --stage preview|final --template` and `--submit FILE` with actual frame observations. A shot selection never approves a whole episode. Preserve real audience feedback separately.

- For every 《卷卷照相馆》 release, write episode-specific copy in `publish_copy.json` beside the video or add the episode to `src/vagent/animation/curly/posts.py`. Use the existing fields. Run `vagent animation notes PROJECT` and inspect `publish_notes.md` beside the final MP4 before delivery. Include distinct Chinese titles, descriptions and hashtags for Douyin and Xiaohongshu, a cover line and discussion question, and English YouTube title, description, tags and hashtags. Check the gags against the finished cut. Replace any generic fallback before delivery. Use `--draft` for animatics. Never upload without a separate request.

From the main VAgent root, use `.venv/bin/vagent animation scaffold <story.txt> --out output/Animation-Studio/<project> --auto` for a new film. Use one new folder for each project and language. Keep the requested language. Inspect `shots.jpg` and `review.json`, including inferred voices and estimated subtitle timing. For edits use `animation preview` or `animation render` on the project, optionally with `--board <edited.json>`. Refresh the local gallery with `.venv/bin/vagent animation library`.

Deliver the MP4 with embedded artwork and a visible cover from frame zero. Keep the gallery JPEG in `build/` and the editable `studio.html` with the project. Preserve the entire directory including `build/`. Skip the robot host, Manim sky, robot QA and `clean_output.py` for this route. See [the Animation Studio guide](../../docs/animation-studio.md) for the supported cast and scenes.

## 0. Find vagent

This skill lives inside the main vagent folder (`<vagent>/skill/make-video`, symlinked into `~/.claude/skills`, `~/.codex/skills`, and `~/.agents/skills`).
Always resolve `<vagent>` from this skill's real directory (never use older/separate worker clones such as `vagent-agent-worker` or nested worktrees):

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

- Detect the source language from the supplied script. If it is Chinese, produce both the Chinese portrait Robot video (1080×1920) and the English portrait Robot video (1080×1920), with clean single-language subtitles on each video (Chinese on the Chinese video, English on the English video). Generate a **conversational spoken-English transcreation** (`script_en.txt` and `narration_en`) when the user does not supply one — **never a stiff word-for-word translation**. Keep the Chinese source, English script, and both videos in the same episode folder.
- **Spoken-English Transcreation Standard (mandatory for ALL agents when adapting Chinese → English)**:
  - **Voice & persona**: Sound like a sharp native creator talking directly to a friend in a YouTube Short or podcast — warm, rhythmic, clear, and easy to say out loud. Never sound like a translated essay, textbook, or corporate memo.
  - **Use natural spoken contractions**: Prefer `don't`, `doesn't`, `isn't`, `won't`, `can't`, `you're`, `we're`, `it's`, `that's`, `here's`, `let's` instead of stiff written forms (`should not`, `does not`, `cannot`, `it is`).
  - **Break up Chinese sentence structure & translationese**: Talk directly to `"you"` / `"we"`, use crisp everyday verbs, and keep most shots to **6–16 English words** (one clean breath). Avoid robotic calques like `First, ... Second, ... Third, ... Fourth, ... Fifth, ...` (prefer spoken cadence like `One: ... Two: ... Three: ...` or `First, ask... Next, ask...`) and written essay transitions (`Furthermore`, `Therefore`, `Moreover`, `In conclusion`, `Of course,`, `In the end,`).
  - **Preserve meaning, never invent facts**: Keep the author's exact thesis, logical sequence, stance, and every number unchanged — do not add claims, stats, or hype not in the Chinese source — while freely recasting phrasing so it flows like native spoken English.
  - `vagent episode check --phase pre-tts` enforces this with `SB011` warnings: fix any `SB011` spoken-English warning before running TTS.
- For a Chinese source, the final episode folder must keep exactly these publishable deliverables together: `script_zh.txt`, `script_en.txt`, the Chinese portrait video, the English portrait video, and `publish_notes.md`. `publish_notes.md` must contain, for each language, the key quote(s), theme, concise publishing overview, and topic/hashtag list. The script text files are the source/adaptation used for the corresponding videos, not a later summary.
- If it is English, produce only the English portrait Robot video (1080×1920), and keep the English source and video in the same episode folder. Do not create a Chinese version unless the user asks for one.
- For an English source, keep `script_en.txt`, the English portrait video, and `publish_notes.md` with the English publishing overview and topics.
- These are defaults; an explicit request for one language, another format, or another style overrides them.
- For multiple `Chapter` sections, keep the chapter files together in one parent folder. Create one video per chapter when the user asks for episodes; if the user asks for one complete long video, concatenate the chapter videos in order and verify that subtitles remain visible after concatenation.

## 2R. Robot style (default — HARD SPECIFICATION across all agents)

Every agent (Codex, Antigravity, Claude Code) MUST follow these exact rules so output animation, layout, and voice stay 100% consistent across runs. Do not stop for storyboard confirmation (the user wants the video made directly).

### Non-negotiable contract (NEVER deviate unless the user explicitly asks)

1. **NO 9-grid props (`道具图_v1.png` is retired).**
   - Do **NOT** generate a 9-grid props sheet or call Codex image generation.
   - Do **NOT** add `stations` or `hold` entries to `BEATS`.
   - Always declare in `robot2/beats.py`:
     ```python
     PROPS = []
     SOLID_PROPS = False
     MACHINE = None
     SVG_DIAGRAMS = False
     SVG_PROPS = []
     ```
2. **100% Frameless Transparent Manim Sky Stage (`MANIM_SKY_OVERLAY`, mandatory for BOTH `zh` and `en`) + Default `ACTOR = "cycles_lakeside"`.**
   - **Default stage engine (MANDATORY unless user explicitly asks for Three.js / midnight road)**:
     - Always declare `ACTOR = "cycles_lakeside"` in `robot2/beats.py` (automatically emitted by `vagent episode scaffold`).
     - `robotfilm.robot_story` automatically invokes `prepare_cycles_lakeside_stage(...)` in `robotfilm/blender_cycles_episode.py` to render the unbroken 100% Blender Cycles lakeside shot (**4.5s 5-skip stone-skipping hook → smooth glide onto the exact same cedar pier → live audio lip-sync & 22-DOF full-body semantic acting automatically mapped from spoken subtitles via `build_semantic_gesture_timeline`, with `use_persistent_data=False` + `detect_black_water_frames` self-healing guard**), mixes the synchronized stone-skipping Foley SFX under the `-16.0 LUFS` narration, and overlays the bilingual 4.5s opening kinetic headline.
   - **Frameless (`无灰框`) Manim Sky Rules (MANDATORY for `cycles_lakeside`)**:
     - **ZERO gray box / ZERO dark backdrop card / ZERO `fade_in_panel(style="soft")`!** Either omit `fade_in_panel(...)` completely or pass `style="frameless"` so luminous vector animations float directly in the real Cycles twilight dusk sky with zero banding!
     - Use `crisp_txt` from `robotfilm.manim_kit` (dark halo stroke `#040A18` around luminous text) for crisp readability directly over the dusk sky.
     - **≥80% pure living animated visual diagrams** (orbits, live charts, city skylines, physics simulations, causal loops, molecular/wave animations); reserve text-only golden quote layouts strictly for the single closing act (~15–20% of runtime).
     - Start Act 1 cleanly at `t >= 5.95s` (timeline time, so after the ~1.2s fast-hook trim it appears right after the 4.5s stone-skipping hook & opening title finish!).
   - **Do NOT fall back to generic `AutoSkyExplain` cards in production.** Set `MANIM_AUTO = False` and wire the bespoke scripts explicitly in `robot2/beats.py`:
     ```python
     ACTOR = "cycles_lakeside"
     MANIM_AUTO = False
     MANIM_DIAGRAM_FPS = 20
     MANIM_SKY_FRAMELESS = True
     MANIM_SKY_OVERLAY = {
         "zh": {
             "script": "robot2/manim_sky_zh.py",
             "scene": "SkyExplainFull",
             "fps": 20,
             "x": 40,
             "y": 265,
             "width": 1000,
             "height": 560,
             "alpha": 1.0,
         },
         "en": {
             "script": "robot2/manim_sky_en.py",
             "scene": "SkyExplainFull",
             "fps": 20,
             "x": 40,
             "y": 265,
             "width": 1000,
             "height": 560,
             "alpha": 1.0,
         },
     }
     ```
   - *(Legacy/opt-in Three.js midnight road stage: pass `--actor three3d` or set `ACTOR = "three3d"`, `x=40, y=385, width=1000, height=600`, or `SKY_OVERLAY` with `engine: "hyperframes"` when explicitly requested.)*
   - **Stage visual standard** (must match across all episodes and agents):
     - **Dual-Engine Sky Stage Division (`Manim` vs `HTML5/GSAP hf_kit`) — CHOOSE THE RIGHT ENGINE FIRST**:
       - **Manim (`robotfilm.manim_kit` → `robot2/manim_sky_<lang>.py`)**: Hard science, physics, cryptography, quantum computing, algorithms, math curves, causal/game-theory mechanisms, and hand-drawn vector fable characters (`MANIM_SKY_OVERLAY` or `SKY_OVERLAY` with `"engine": "manim"`).
       - **HTML5 + GSAP (`robotfilm.hf_kit.HFStageBuilder` → `robot2/hf_sky_<lang>.html` via `render_hf_sky.mjs` on Apple Metal GPU)**: Modern UI motion, financial/earnings KPI dashboards (`act_finance_dashboard`), Vox/NYT news highlighter spotlights (`act_news_spotlight`), macOS code/terminal execution demos (`act_code_terminal`), social/product UI mockups (`act_social_ui_card`), **frame-exact AE/LottieFiles vector animations (`act_lottie_spotlight` or `lottie="shield_pulse"|"coin_orbit"|"alert_radar"|"rocket_launch"|"lock_unlock"|"spark_check"|"/path/to/any.json"`, driven via `lottie-web` `goToAndStop(frame, true)` with zero jitter)**, roadmaps (`act_timeline_rail`), and high-contrast glass compares (`act_split_compare`). Wire via `SKY_OVERLAY = {"zh": {"engine": "hyperframes", "html": "robot2/hf_sky_zh.html"}, "en": {"engine": "hyperframes", "html": "robot2/hf_sky_en.html"}}` in `robot2/beats.py`, alternate transitions (`"morph"`, `"whip"`, `"match"`, `"wipe"`), and keep `act_closing_quote` to **at most 1 closing beat**.
     - **Use the shared pixel-verified kit `robotfilm.manim_kit`** (`from robotfilm.manim_kit import SkyStageScene, configure_sky_stage, header_pill, footer_pill, pill, txt, soft_bloom, make_spring, spring_eval, spring_out, snappy_spring, bouncy_spring, gentle_spring, spring_pop_in, spring_stagger, build_spotlight_quote, build_breaking_ceiling, build_flywheel_loop, build_one_way_trapdoor, build_quantum_interference, build_qkd_eavesdrop, build_lattice_shield, build_pipeline_stages, build_iceberg_reveal, build_shock_yield_curve, build_particle_sieve, build_rolling_snowball, build_dual_curve_data, build_causal_loop, build_spotlight_defocus, build_scale_distortion, build_direct_vs_detour, build_dot_matrix_budget, build_choice_bifurcation, build_perspective_morph, build_balance_fulcrum, build_spatial_reflow_checklist, build_cursor_correction, build_branching_tree, build_dual_pillars_banner, build_fork_stress_test, build_selective_filter, build_distance_compress_meters, build_recharge_breather, build_compare_gauges, build_ratio_ruin_bar, build_two_axis_quadrant, build_checklist_cards, build_repeated_game_tracks, build_three_step_loop, build_layer_sprout, build_knowledge_network, build_foundation_plinth`). The renderer injects `PYTHONPATH=<vagent>` automatically when compiling sky scripts. Compose and customize these verified building blocks rather than calculating raw pixel offsets from scratch, so alignment and margin bounds stay zero-defect on the first render.
     - **Remotion-Style Spring Physics & Cinematic Inter-Act Transitions (MANDATORY for crisp modern motion)**:
       - **Spring easing**: Use `spring_out` (balanced overshoot for cards/acts), `snappy_spring` (crisp punch for nodes/shields/highlights), `bouncy_spring` (playful badges/icons), `gentle_spring` (zero-overshoot settle), or `make_spring(damping=..., stiffness=..., mass=...)` plus `spring_pop_in(mob)` / `spring_stagger(mobs)` instead of plain linear/smooth `FadeIn`.
       - **Cinematic act cuts (replace repetitive `fade_out_act` → `FadeIn`!)**: Alternate `SkyStageScene`'s 3 single-call inter-act transitions (each accepts `build_*` act dicts or `VGroup`s directly and auto-cleans updaters):
         - `self.slide_cut(act_prev, act_next, at=t, direction="left")` — coherent lateral push-pull cut with `snappy_spring` settle.
         - `self.zoom_through(act_prev, act_next, at=t)` — zoom past the previous diagram into the deeper mechanism with `spring_out` focus-in.
         - `self.wipe_reveal(act_prev, act_next, at=t, direction="right", beam_color=C_GOLD)` — luminous energy beam sweeps across the frosted stage to unveil the next act.
     - **Dynamic Mechanism-First Visual Standard (MANDATORY default for ALL episodes and ALL agents)**:
       - **Anti-Text-Card-Slideshow Rule (CRITICAL — User Preference)**: **NEVER turn an episode into a slideshow of static text cards** (`build_spotlight_quote` repeated multiple times, `build_dual_pillars_banner` back-to-back, or excessive Mode D `holo_split` text boxes). Across ALL topics (tech/STEM, finance/investing, AI, strategy, philosophy), **at least 80% of body acts MUST be living, domain-native animated visual mechanisms** (moving particles/waves/packets, curves racing, levers/fulcrums tipping, shields deflecting, flywheels orbiting, pipelines illuminating, icebergs revealing, snowballs rolling, or custom Manim vector animations). Reserve **`build_spotlight_quote` for AT MOST ONCE per episode** (strictly the final closing manifesto beat). Explicitly set `"layout_mode": "sky_stage"` in `robot2/beats.py` on every core mechanism shot so Mode D (`holo_split`) never hijacks the sky animation.
       - **Anti-Label-Slapping Rule (CRITICAL)**: NEVER paste arbitrary topic words onto generic abstract geometry (e.g., never slap `"Debt / Divide / Global"` onto `□ / △ / ○` or reduce a complex financial mechanism to a plain line between two dots). Ask before choosing any visual metaphor: *"If I hide the text, does this shape specifically evoke this exact idea?"* If not, DO NOT force an abstract metaphor — build a **domain-native animated mechanism**!
       - **Fable & Storybook Character Animation Rule (MANDATORY for narrative/fable acts)**: Whenever an episode (or an individual act, such as an opening fable/parable/anecdote) features **concrete physical characters, animals, objects, or natural scenes** (e.g., a little bird fighting a strong wind, an old owl on a branch, a traveler on a path, a frog in a well), **DO NOT flatten that act into an abstract business diagram or labeled circle/bar** (such as `build_breaking_ceiling` or `build_compare_gauges`). Instead, **hand-craft bespoke Manim vector character/scene animation** directly inside `robot2/manim_sky_<lang>.py` (`1000×600` soft midnight aura, staying within safe stage bounds `x ∈ [-4.2, +4.2], y ∈ [-2.1, +2.0]`, zero Pango calls inside `always_redraw`, living idle motion like flapping wings, curling wind streamlines, blinking owl eyes, drifting leaves). When a script opens with a fable and transitions into commentary/analysis (e.g., bird & wind fable → AI strategy), **hybridize across acts**: animate the fable act(s) with bespoke vector story characters, then transition smoothly into living `manim_kit` mechanism motifs for the analytical acts!
       - **Science / Algorithm / Cryptography Mechanism Animation Rule (MANDATORY for tech & STEM explainers)**: Whenever an episode explains **cryptography, quantum computing, algorithms, protocols, physics, or engineering pipelines**, animate the actual physical or computational mechanism using `manim_kit` sci-tech primitives (`build_one_way_trapdoor`, `build_quantum_interference`, `build_qkd_eavesdrop`, `build_lattice_shield`, `build_pipeline_stages`, `build_dual_curve_data`) or custom Manim vector physics scenes (zero plain text-card filler).
       - **80 / 20 Dynamic Mechanism-First Ratio**: Aim for **~80% (4–6 acts) hard-matched living visual mechanisms** (using the builders below or custom Manim vector scenes where motion has a **1-to-1 physical/logical isomorphism** with the narration) paired with **<= 20%** crisp structural anchors (at most 1 closing `build_spotlight_quote`, plus 0–1 high-clarity comparison/checklist only when genuinely needed):
         - **Breaking limits / glass ceiling / cognitive boundaries** → `build_breaking_ceiling(ceiling_label=..., core_label=..., above_label=...)`: `FadeIn(m["static"])`, `self.add(m["dynamic"])`, animate `m["progress"].animate.set_value(0.48)` (impact & cracks) then `1.0` (shatter & golden breakthrough).
         - **Zero-fake-number conceptual flywheel (learning / habit / creation cycle)** → `build_flywheel_loop(stations=(...), core_label=...)`: `FadeIn(m["static"])`, `self.add(m["dynamic"])` (twin luminous orbiting pulses, zero fabricated numbers).
         - **Single soul manifesto quote climax** → `build_spotlight_quote(quote_lines=(...), kicker=..., accent_color=C_GOLD)`: `self.go(m["enter"](), run_time=0.95)`.
         - **Surface vs hidden reality ("elections change faces, problems remain" / "conclusion vs hidden assumptions")** → `build_iceberg_reveal(surface_label=..., surface_sub=..., waterline_label=..., layers=[(lbl, col), ...])`: `FadeIn(m["static"])`, `self.add(m["dynamic"])`, animate `m["reveal"].animate.set_value(1.0)` to light up all 3 submerged strata.
         - **Causal shock → spiking curve ("budget fights push up Treasury yields" / risk premium / surge)** → `build_shock_yield_curve(y_label=..., x_label=..., baseline_label=..., shock_label=..., spike_label=...)`: `FadeIn(m["static"])`, `self.add(m["dynamic"])`, animate `m["shock"].animate.set_value(0.42)` (calm baseline) then `m["shock"].animate.set_value(1.0)` (shock strike + crimson spike).
         - **Filtering illusions from truth ("facts, data & practice filter claims")** → `build_particle_sieve(input_label=..., sieve_label=..., output_label=..., reject_label=..., pass_label=...)`: `FadeIn(m["static"])`, `self.add(m["dynamic"])`, animate `m["flow"].animate.set_value(1.0)`.
         - **Exponential compounding / accumulation** → `build_rolling_snowball(...)` / `build_dual_curve_data(...)` / `build_causal_loop(...)`.
         - **Finite time / life weeks / probability scarcity** → `build_dot_matrix_budget(...)`.
         - **Focus vs distraction (literally about ignoring noise)** → `build_spotlight_defocus(...)`.
         - **Reality vs catastrophizing / short-term pain vs long-term growth** → `build_scale_distortion(mode="halo" | "growth", ...)`.
         - **Same object viewed from multiple angles (literally about perspective)** → `build_perspective_morph(...)`.
         - **Choices branching into futures / trade-off balance** → `build_choice_bifurcation(...)` / `build_balance_fulcrum(...)`.
     - Canvas: `1000×600`, `frame_width=10.0, frame_height=6.0`, `30fps`, `transparent=True`, placed at `x=40, y=385` (below the moon, above the hills and robot).
     - Panel: `self.fade_in_panel(at=...)` defaults to `style="soft"` (14-layer silky borderless midnight aura + floating `ambient_dust=True` — preferred for cinema-grade visuals floating seamlessly in the starry sky); pass `style="card"` only when a crisp boxed container (`#091126` @ `0.78`) is needed for dense tables.
     - Semantic palette: coral `#FF5A6E` (warning/trap/flaw), mint `#34E8B8` (truth/action/clarity), gold `#FFD166` (key insight/highlight), crisp white `#F2F5FA` for body text.
     - Typography: `Noto Sans CJK SC` bold (Chinese) / `Inter` or `Noto Sans CJK SC` bold (English), high contrast, never overflowing the panel bounds.
     - **Zero-Freeze Living Motion v2 & Kinetic Transitions**: `self.fade_in_panel(at=...)` automatically adds subtle stage-level floating star-dust (`ambient_dust=True`), `footer_pill(..., sheen=True)` & closing banners sweep a metallic gold Keynote sheen every ~4s, and all major `manim_kit` workhorse primitives (`build_causal_loop`, `build_cursor_correction`, `build_dual_pillars_banner`, `build_branching_tree`, `build_relationship_graph`, `build_knowledge_network`, `build_dual_curve_data`, `build_growth_curve`, `build_balance_fulcrum`, `build_spatial_reflow_checklist`, `build_iceberg_reveal`, `build_shock_yield_curve`, `build_particle_sieve`, `build_fork_stress_test`) include zero-allocation living idle motion & cached static/dynamic text rendering out of the box (plus reusable `living_pulse_dot`, `living_beacon`, `living_sheen_sweep`, `living_glow_pulse`). Mix kinetic act handoffs (`self.slide_out_act(...)`, `self.dive_out_act(...)`, `self.slide_in_act(...)`) with `self.fade_out_act(...)` so consecutive acts feel edited rather than repetitively cross-faded.
     - **Manim vector guardrail**: Always pass Manim vectors (`UP * 0.2`, `RIGHT * 0.28`, or `np.array([...])`) — **never** bare Python lists (`shift=[0, 0.2, 0]`) — to `FadeIn`/`FadeOut`.
     - **Narrative structure & dwell time**: Group related shots into **4–7 sustained conceptual acts/visual models** (e.g., 2D orthogonal axes, side-by-side contrast cards, progressive 3-question checklist, causal flow, balance scale, feedback loop) synced via `sync_to(t)` against the real `timeline*.json` timestamps. **Never flash a new card every 2 seconds or rebuild an identical diagram across consecutive short shots** — keep the active conceptual visual on screen for the entire logical paragraph/argument and progressively highlight or add elements as each sub-sentence is spoken. **Never leave the frosted sky panel empty for >1.5s between acts** — hand off back-to-back (`slide_out_act` / `dive_out_act` / `fade_out_act` immediately before the next act enters).
     - **Preferred high-craft motifs (use these first whenever the narrative fits)**:
       - **Total-to-parts / 3-point takeaways / closing checklist** → prefer `build_spatial_reflow_checklist(...)` over static `build_checklist_cards`:
         ```python
         comp = build_spatial_reflow_checklist(kicker=..., hero_title=..., hero_sub=..., dock_badge=..., items=[("01", head, detail, col), ...])
         self.add(comp["backdrop"]); self.go(comp["enter_hero"](), run_time=0.85)
         self.sync_to(t_reflow); self.go(comp["reflow_to_dock"](), run_time=0.88)
         for i in range(len(comp["rows"])):
             self.sync_to(row_ts[i]); self.go(comp["enter_row"](i), run_time=0.48); self.go(comp["spotlight_row"](i), run_time=0.46)
         self.sync_to(t_unify); self.go(comp["unify_rows"](), run_time=0.48)
         ```
       - **Misconception flip (`不只是 A，而是 B` / `A ≠ B`)** → `build_cursor_correction(card_tag=..., wrong_text=..., right_text=..., cursor_label=..., sub_note=...)`: always `FadeIn(cc["static"])` first, then `self.add(cc["dynamic"])`, animate `cc["progress"].animate.set_value(0.18)` to show red squiggle + cursor entry, then `set_value(1.0)` (`rate_func=rate_functions.linear`) for live delete → retype → green `✓`.
       - **Domain expansion (`不仅适用于 A，也适用于 B` / hierarchy split)** → `build_branching_tree(root_label=..., left_branch=..., right_branch=..., leaves=[(tag, body, col), ...], focus_side="right")`: reveal `root` → `elbow_dim + dim_branch` → `elbow_focus + focus_branch` → `stem + leaves[0]` → `leaf_connectors[0] + leaves[1]`.
       - **Linear vs exponential / numeric divergence** → `build_dual_curve_data(..., early_zone_ratio=0.25, early_zone_label=...)`: animate `tracker_a` then `tracker_b` to `x_max`, then `FadeIn(chart["callouts"])`.
       - **AI acceleration vs human craft / effort meters** → `build_distance_compress_meters(...)`: `FadeIn(static)`, `self.add(dynamic)`, animate `compress → 1.0`, `meter1 → 92`, `meter2 → 100`.
       - **Pause / rest / enthusiasm recharge interlude** → `build_recharge_breather(...)`: `FadeIn(static)`, `self.add(dynamic)`, animate `breath → 1.5` concurrently with `charge → 100`.
     - **Tactile Semantic Foley & 3-Track Melody-Free Cinema Audio (NO auto background music)**: `vagent.audio.mix` implements 3-track melody-free broadcast sound design:
       1. **Broadcast Voice (`-16 LUFS`, `BROADCAST_VOICE_POLISH = True`)**: gentle high-pass (`75Hz`) + broadcast compressor + De-esser (`7.6kHz` sibilance control) before exact 2-pass `-16.0 LUFS` loudnorm.
       2. **Semantic Foley SFX (`MICRO_SFX = True`, `robotfilm/sfx/`)**: studio Foley library (`paper_turn`, `highlighter_sweep`, `key_tap`, `glass_tap`, `sub_drop`, plus `pop`, `click`, `chime`, `whoosh-short`, `impact-bass-1`) auto-mapped from `HERO_BROLL`, `EVIDENCE_CARDS`, Mode D `holo_split`, `manim_sky_<lang>.py`, or explicit `SFX_EVENTS`, with automatic `-3 dB` voice-aware ducking and **`0.25s` pre-quote breath vacuum (`BREATH_VACUUM = True`, `-18 dB`)** before golden soul quotes.
       3. **Optional Spatial Room Tone (`ROOM_TONE = False` default; opt-in `"auto"|theme`, `-30 LUFS`, zero melody)**: disabled by default for studio-clean spoken narration (avoids synthetic rain/hiss noise); opt in per episode with `ROOM_TONE = "auto"` or a specific theme when desired. **Never enable background music (`audio.music: false`, never set `AMBIENT_MUSIC = True`)**.
     - **Clean Static Borderless Subtitles (`KINETIC_CAPTIONS = False`, `SUBTITLE_PANEL = False`, locked default)**: Render crisp, static white-with-gold-highlight outlined subtitles directly over the scene with **no dark capsule/panel box** and **no kinetic word-pop / moving-pill / slide animation**. (Only enable `KINETIC_CAPTIONS = True` or `SUBTITLE_PANEL = True` if the user explicitly asks for them.)
3. **Locked Voice, Global Sentence Cache & Fast Draft Channel.**
   - Always synthesize through `story.render <folder> --stills` using the machine's `config/local.yaml` (Chinese final: `CosyVoice 2`, `cv2:me`, `speed: 1.05`, fixed `seed: 42`, `keepalive_s: 3600` resident warm worker with cached prompt acoustic features, `reference_voice: "cv2:me"` uses the same reference WAV and transcript throughout the episode, including Whisper ASR retries on nearby seeds; English: Kokoro `am_michael`, `speed: 1.0`).
   - **Global per-sentence audio cache (`<vagent>/.cache/tts/`)**: Every synthesized sentence is cached globally by `(provider, model, voice, speed, instruct, text)`. Re-rendering animations or editing 1 line hits the cache in **~0.1s** for all unchanged lines (never invalidated by `clean_output.py`, auto-invalidated only if `engines/prompts/me.wav` itself is replaced). Manage with `.venv/bin/vagent tts status | warmup | stop | cache`.
   - **Fast local Chinese draft channel (`--tts fast`)**: When iterating on visuals, pacing, or Manim animations before final audio, pass `--tts fast` (uses local Kokoro `v1.1-zh` `zm_010` with mixed zh+en phonemization, ~20s for a 2-minute script, isolated cache namespace). Always re-run `story.render <folder> --stills --tts final` before producing the final publishable Chinese MP4.
   - **Never** override voice, seed, instruct, or speaking rate in episode code or ad-hoc scripts, and **never** bypass `vagent.audio.mix` (48 kHz stereo, `-16 LUFS`).
   - **Title boundary rule**: If the script has a title line that is spoken in shot 1, ensure shot 1's `narration` ends with `\n` (or its original sentence-ending punctuation) so `story/narrate.py` splits the title into its own TTS sentence and never glues the title onto the first body sentence.
4. **Locked V2 Next-Gen Fast3D Stage, Kinetic Captions, 3-Track Audio & Commercial IP Actor Defaults.**
   - Always keep these V2 next-gen defaults in `robot2/beats.py` (locked default in `vagent episode scaffold`, `robot_story.py`, and `SKILL.md`; pass `--actor 2d` / `--render-mode cairo` ONLY if the user explicitly asks for the legacy 2D puppet or old Cairo backdrop):
     ```python
     ACTOR = "three3d"              # locked default: Fast3D Full 3D Stage + Ceramic-White Commercial IP Robot
     THREE3D_FULL_STAGE = True      # full-stage QA uses the same 3D world as the VideoToolbox export
     # Set THREE3D_CINEMATIC to False for the lightweight look. Without half-float targets,
     # stage lighting and shadows remain active, while lens effects are skipped.
     THREE3D_AUTO_CAMERA = True    # automatic moves, subject tracking and focus cues from the script and gestures
     THREE3D_CINEMATIC = True      # world lighting, set dressing, contact shadows and depth of field
     THREE3D_STYLE = "stage"        # "stage" (default) | "medium" | "closeup"
     THREE3D_WALK_IN = True         # smooth forward road walk-in (automatically disabled in `quantum_vault`, where robot stays standing stationary)
     THREE3D_PACE = True            # always-forward strolling (automatically disabled in `quantum_vault`, where robot stays calmly standing in place)
     THREE3D_CLOSEUPS = True        # smooth TED-talk waist-up `medium` push-in on 1-2 stationary gold-quote climax shots
     THREE3D_LAYOUT_MODES = True    # 4-mode director layout auto-switching: editorial | sky_stage | ted_closeup | holo_split
     THREE3D_WORLD_THEME = "auto"   # auto | midnight_forest | quantum_vault | rainy_metropolis | morning_metropolis | warm_atelier | editorial_studio | macro_warroom | zen_ink_pavilion | bio_horizon | cloud_observatory
     SKY_ENGINE = "auto"            # dual-engine SKY_OVERLAY: auto ("hyperframes" glassmorphism harmonized to all 10 3D world themes; "manim" for math/fables)
     FAST_HOOK = True               # 0.3s crisp scroll-arresting opening entry (disable only if user requests slow lead-in)
     KINETIC_CAPTIONS = False       # locked default: static clean subtitles (NO kinetic word-pop / moving-pill animation)
     BROADCAST_VOICE_POLISH = True  # -16.0 LUFS broadcast compression + 7.6kHz De-esser
     ROOM_TONE = False              # default off for studio-clean voice (opt-in "auto" or theme name if ambient air desired)
     BREATH_VACUUM = True           # 0.25s -18 dB acoustic breath vacuum right before golden soul quotes
     MICRO_SFX = True               # semantic Foley cues (paper_turn, highlighter_sweep, key_tap, glass_tap, sub_drop)
     # Optional Mode A editorial plugins (strongly recommended when script has dates/statements or needs a 4s visual hook):
     # HERO_BROLL = [{"slot": "opening_hook", "duration": 4.0, "provider": "auto", "headline": "...", "subtitle": "...", "transition_out": "zoom_out"}]
     # EVIDENCE_CARDS = {2: {"text": script_text, "end_shot_id": 3, "theme": "vox_cream", "pip_mode": "top_right_circle"}}
     # Optional: plug in a high-precision Blender-sculpted .glb robot shell (see three_robot/engine/GLB_RIG_SPEC.md):
     # THREE3D_GLB_MODEL = "robot2/assets/custom_robot.glb"
     WORLD = "color"
     WORLD_DECORATION = "default"
     MOOD_LIGHTING = True   # smooth 1.4s emotional sky tint (calm/tension/warm/clarity; explicit per-shot BEATS[id]["mood"])
     CLOSING_FADE = True    # smooth 0.65s cinema midnight fade-out on final frames
     STEADY_CAMERA = True
     COVER_TITLE = True
     BILINGUAL_SUBTITLES = False
     SUBTITLE_PANEL = False         # locked default: NO dark capsule/panel box behind subtitles
     SKY_WORDS = False
     QUOTES = False
     ```
   - Per-shot 3D overrides inside `BEATS[shot_id]`: optional `three3d_move` (`"auto"` | `"stand"` | `"right"` | `"left"`), `three3d_framing` (`"stage"` | `"medium"` | `"closeup"`), `three3d_style` (`"hook_direct"` | `"empathy_shrug"` | `"enumerate_123"` | `"present_sky"` | `"chest_sincere"` | `"confident_closer"`), and `layout_mode` (`"editorial"` | `"sky_stage"` | `"ted_closeup"` | `"holo_split"`, plus optional `pip_mode`: `"corner_circle"` | `"hidden"`, `editorial_asset`, `editorial_overlay`, `transition_out`: `"zoom_out"|"fade"|"none"`, or `holo_card`).
   - Optional Mode A editorial plugins on `robot2/beats.py`:
     - **Vox-Style Evidence Cards (`EVIDENCE_CARDS = {shot_id: script_text_or_spec}`)**: Powered by `robotfilm.evidence_capture.render_vox_evidence_card`, extracts grounded verbatim facts (dates, actors, key quotes, caveat notes — zero copyright risk, zero fabrication) and renders 3D-tilted paper-grain excerpt cards with animated `HFKit.highlighterSweep` and rubber-stamp impact.
     - **4-Second GenAI Hero B-Roll Slot (`HERO_BROLL = [{"slot": "opening_hook", "duration": 4.0, "provider": "auto", "headline": "...", "transition_out": "zoom_out"}]`)**: Powered by `robotfilm.broll.prepare_hero_broll_slots`, strictly clamped to 2.5–5.0s and max 2 slots/episode with zero-text prompt guard (`veo3` / `kling3` / `seedance` / `wan_local` / `local_clip` / offline `procedural` fallback), compositing crisp deterministic kinetic headlines on top and handing off via seamless **Zoom-Out** into the 3D robot stage.
   - Built-in automatic visual polish (no extra per-episode flags needed): 3D PMREM midnight studio reflections + audio-driven OLED visor eyes & 7-band voice waveform + breathing Ken Burns parallax camera (`BREATHING_CAMERA = True`) + subtle mood vignette (`CINEMA_VIGNETTE = True`), smooth mountain ridges + mood-tinted valley mist + 3-tier pines, radial-gradient moon & streetlamp halos with volumetric night light cones, stage-clear portrait roadside lamps (`y > 985`), `jieba` Chinese word-boundary anti-split frosted-glass subtitles with 7px micro-lift, editorial hero cover (eyebrow kicker/hairline + luminous gold divider + safe-margin auto-wrap; optional `cover_kicker` / `cover_kicker_en` in `storyboard.json`), and 0.65s closing fade-out.
   - Never disable `COVER_TITLE` (`robot_story.py` keeps the golden opening cover title unobstructed on `cover*_portrait.png` and embedded MP4 artwork, then floats cleanly out into the Manim sky stage after `LEAD_IN`).
   - No floating words in the picture while it plays except subtitles and the structured Manim sky stage.

### Step-by-step production flow

> **Command-shape rule (for zero-prompt autonomous runs)**: Invoke `.venv/bin/vagent review`, `.venv/bin/python -m story.render`, `.venv/bin/python -m robotfilm.shotlist`, and `.venv/bin/python -m robotfilm.robot_story` as clean standalone commands — **never** prepend inline env vars (`PATH=...`, `ANTIGRAVITY_REVIEW_TIMEOUT=...`) or append shell redirections/chains (`> log 2>&1`, `&&`, `;`). `three_actor.py` automatically resolves a healthy local Node binary without `PATH` overrides, and standalone commands stay matched by CLI prefix allowlists across episodes.
>
> For a render that skips the Antigravity review, pass `--skip-antigravity` directly to `robotfilm.robot_story`. Use the existing renderer approval for `--lang zh`, `--lang en`, or `--lang all`, including QA frame rendering when it needs the local browser port.

1. **Scaffold, Optional Hook Diagnosis, Storyboard, and Voice (`vagent episode scaffold` + `hook_options.md` + `storyboard.json` + TTS).**
   - New scaffolds set `THREE3D_SEMANTIC_DIRECTION = True`. Use `vagent.episode.director.generate_manim_sky_script` after voice alignment for subtitle-timed demonstrations. Preserve authored sky scripts and explicit shot settings. Inspect the setup and the spoken turning point in both languages.
   - For Chinese reference-locked narration, review `speaker_check` in the timeline and the mixed track results in `build/speaker_final_zh.json`. Repair flagged lines using the original voice and context. Keep natural emphasis and recheck the finished audio after any processing.
   - Kick off fast with the schema-safe scaffold (strips `# headings` & `**bold**`, validates `DIAGRAM_KINDS`, estimates spoken duration upfront, runs the lightweight `narrative-copywriter` **STOP-STAY-FEEL-FINISH-SEND** Hook & Arc scorer, and creates `script_zh.txt`, `storyboard.json`, and 3D `robot2/beats.py` with 0 `pre-tts` errors):
     ```bash
     <vagent>/.venv/bin/vagent episode scaffold <script_file> --out <vagent>/output/YYYY-MM-DD_<short-name>
     ```
   - **Pre-production Hook & Arc optional upgrade (`hook_options.md`)**: When the opening lacks conflict/curiosity/contrast (`STOP < 14` or flat background opener), `scaffold` automatically writes 3 zero-fabrication 2-second hook variants to `<folder>/hook_options.md` while keeping the verbatim source active by default (`original`, backed up at `robot2/review/script_zh_original.txt`). Pass `--hook 1|2|3` (or run `.venv/bin/vagent episode select-hook <folder> --choice original|1|2|3` afterward; add `--hook-llm` for optional local LLM refinement) whenever the user wants a viral hook opening instead of verbatim copy. Do not stop for confirmation if the user asked to render directly verbatim.
   - Refine `storyboard.json` with conversational spoken-English `narration_en` (following the **Spoken-English Transcreation Standard** above — natural contractions, short breathy spoken lines, zero literal translationese — and saved verbatim to `script_en.txt`), `highlight` / `highlight_en`, 1–3 `quote` / `quote_en`, cover fields (`cover_title`, `cover_subtitle`, `cover_title_en`, `cover_subtitle_en`), and refined `diagram_zh` / `diagram_en` metadata.
   - **Shot rhythm and sentence length**: Keep each shot short and punchy (ideally 10–20 Chinese characters / 6–16 English words, ~2.5s–4.5s). Split long multi-clause sentences (>25 Chinese chars or >20 English words, >5s) at natural pauses into separate shots so robot motion and subtitles pace crisply while the Manim sky stage stays continuous across related shots.
   - Run `<vagent>/.venv/bin/vagent episode check <folder> --phase pre-tts` and fix every 🔴 before TTS.
   - When the local Antigravity CLI (`agy`) is available, run read-only semantic review before TTS as a standalone command (do not wrap with `&&`, `cd`, or inline env prefixes, so CLI prefix allowlists match across episodes):
     `.venv/bin/vagent review <folder> --lang zh --out robot2/review/antigravity_review_zh.json`
     (and `--lang en` for English when present). Stop before rendering on high-severity findings.
   - Run `<vagent>/.venv/bin/python -m story.render <folder> --stills` (add `--tts fast` for a 20s local draft preview, `--tts final` for CosyVoice 2 production audio) to synthesize `build/voice*.wav`, `timeline*.json`, and `qa*.md` / `alignment*.json`.
2. **Hybrid Act-Level Strategy Routing & Bespoke Manim Sky Stage (`robot2/manim_sky_zh.py` and `robot2/manim_sky_en.py`).**
   - Run `.venv/bin/vagent route <folder> --lang zh --check-tools` (add `--llm` for local CLI LLM routing, or `--theme midnight_forest|quantum_vault|rainy_metropolis|morning_metropolis|warm_atelier|editorial_studio|macro_warroom|zen_ink_pavilion|bio_horizon|cloud_observatory` to override the auto-selected 3D world theme) to classify both the episode and each individual act/paragraph, select the matching 3D world theme, inspect live `ToolRegistry` health, select matching `robotfilm.manim_kit` motifs, and persist `robot2/review/orchestration_plan_<lang>.json`:
     - **Compounding / growth / probability / data (`curve_and_data`)** → curve & data animations (`build_dual_curve_data` with shaded gap & early-zone band, `build_rolling_snowball`, `build_layer_sprout`, `build_cursor_correction`, `build_growth_curve`, `build_ratio_ruin_bar`, `build_compare_gauges`).
     - **Teamwork / roles / org / system coupling (`relationship_structure`)** → relationship topology & branching diagrams (`build_relationship_graph`, `build_branching_tree`, `build_spatial_reflow_checklist`, `build_knowledge_network`, `build_foundation_plinth`, `build_two_axis_quadrant`, `build_dual_pillars_banner`).
     - **Cognitive bias / emotional reaction / decision traps (`contextual_demonstration`)** → contextual scenario & misconception-correction demos (`build_selective_filter`, `build_cursor_correction`, `build_spatial_reflow_checklist`, `build_fork_stress_test`, `build_checklist_cards`) paired with expressive robot poses.
     - **Technical iteration / architecture upgrades / state evolution (`state_transition`)** → state-transition animations (`build_state_transition`, `build_causal_loop`, `build_spatial_reflow_checklist`, `build_three_step_loop`, `build_repeated_game_tracks`, plus optional `broll_evidence_clip`).
   - Mix strategies naturally across acts when an episode spans multiple narrative modes (e.g., contextual opening → data curve → state loop).
   - Once `timeline.json` (and `timeline_en.json`) are generated, read their exact shot timestamps (`start`, `end`, `voice_end`, `duration`) and author `robot2/manim_sky_zh.py` and `robot2/manim_sky_en.py` (`SkyExplainFull`) using `robotfilm.manim_kit`, synced to the exact timestamps via `sync_to(t)`.
   - Bounded self-healing & circuit-breaker recovery are automatic: if a bespoke Manim script fails at render time, `prepare_sky_overlay()` captures stderr and runs up to 2 bounded surgical repair rounds (`deterministic_manim_repair`, plus `llm_surgical_repair` when `VAGENT_ENABLE_LLM_REPAIR=1`), then degrades cleanly to `AutoSkyExplain` and finally to `cairo_native_stage` while logging `robot2/review/sky_recovery_<lang>.json`. Fatal input/data-redline errors abort immediately rather than silently fabricating visuals.
3. **Beats (`robot2/beats.py`).**
   - Declare the locked V2 next-gen contract flags above (`ACTOR = "three3d"`, `THREE3D_FULL_STAGE = True`, `THREE3D_STYLE = "stage"`, `THREE3D_WALK_IN = True`, `THREE3D_PACE = True`, `THREE3D_CLOSEUPS = True`, `THREE3D_LAYOUT_MODES = True`, `THREE3D_WORLD_THEME = "auto"`, `SKY_ENGINE = "auto"`, `FAST_HOOK = True`, `KINETIC_CAPTIONS = True`, `BROADCAST_VOICE_POLISH = True`, `ROOM_TONE = False`, `BREATH_VACUUM = True`, `PROPS = []`, `SOLID_PROPS = False`, `MACHINE = None`, `SVG_DIAGRAMS = False`, `SVG_PROPS = []`, `MANIM_AUTO = False`, `SKY_OVERLAY = {...}` or `MANIM_SKY_OVERLAY = {...}`, `MICRO_SFX = True`, `COVER_TITLE = True`, `BILINGUAL_SUBTITLES = False`, `SUBTITLE_PANEL = True`, `STEADY_CAMERA = True`, `WORLD = "color"`, `WORLD_DECORATION = "default"`). When the script contains concrete dates/statements/reports, add `EVIDENCE_CARDS`; for high-impact hooks, optionally add a 3–4s `HERO_BROLL` slot (`transition_out: "zoom_out"`). For extra-crisp audio-visual sync, add semantic Foley `SFX_EVENTS = {"zh": [...], "en": [...]}` (`paper_turn`, `highlighter_sweep`, `key_tap`, `glass_tap`, `sub_drop`, `whoosh-short`, `chime`); even if omitted, `robot_story.py` automatically derives semantic Foley cues from `HERO_BROLL`, `EVIDENCE_CARDS`, Mode D, quotes, and `manim_sky_<lang>.py`.
   - Define `BEATS[shot_id]` for every shot with natural walking rhythm (`walk`), explicit emotional sky `"mood"` (`"calm"` / `"clarity"` / `"tension"` / `"warm"`), and expressive timed `actions` (`[{"pose": "...", "duration": ...}]`) using our living procedural + Level 2 real human MoCap motion library (all actions auto-blend with Disney elastic overshoot & follow-through + idle breathing!): classic poses (`stand`, `think`, `look_up`, `point`, `shrug`, `read`, `bow`, `hold`, `wave`, `work`, `reflect`, `heart`, `breathe`, `reach`, `cross_arms`), Level 1 procedural clips (`explain`, `dance`, `dance_groove`, `celebrate`, `jump`, `clap`, `run`, `nod`, `shake_head`, `moonwalk`, `crouch`, `stretch`, `salute`), and **Level 2 real CMU human MoCap clips** (`mocap_talk`, `mocap_dance`, `mocap_leap`, `mocap_jump`, `mocap_bboy`, `mocap_footwork`, or `"bvh:/path/to/custom.bvh"` for any Mixamo/CMU `.bvh` file; optional `"flip": True` to face left). Use `drift="leaves"` / `"paper"` sparingly on still shots so the foreground stays alive. Use `angle=` at most twice per film on still shots only (`"three_quarter"` or `"back"` — avoid `"low"` while the Manim sky stage is active, as upward tilt pushes the moon into the top edge of the stage).
   - When the story explicitly involves multiple speaking people interacting, `ACTORS` may be used (still without ground props).
   - Keep source text in `script_zh.txt`; any Chinese polish goes to `script_zh_adapted.txt` and is not rendered unless explicitly enabled.
4. **Shot list, 15s Pre-Render QA Frames (`--qa-frames`), render, and visual QA.**
   - Run `.venv/bin/vagent episode check <folder> --phase pre-render` and `.venv/bin/python -m robotfilm.shotlist <folder>`; fix all 🔴 errors and "nothing moves" warnings.
   - Run `.venv/bin/python -m robotfilm.robot_story <folder> --qa-frames` (~15s; add `--vlm auto|gemini|openai|ollama:<model>|off`, `--auto-repair`, or `--aesthetic-threshold 85`): this renders 6–8 full `1080×1920` composited key frames into `robot2/review/qa_frames_<lang>/` + `qa_grid_<lang>.png`, runs automatic preflight gates (`COVER_CLIP`, `SUBTITLE_CLIP`, `SKY_DEGRADED`, `SKY_LAYOUT`), AND runs the **5-metric VLM Aesthetic Critic (0–100)** (`Hook Punch`, `Typography Hygiene`, `Visual Entropy`, `Layer Harmony`, `Metaphor Fidelity`, persisted to `robot2/review/aesthetic_critic_<lang>.{json,md}`). Any metric or act scoring `< 85` outputs exact repair suggestions and (with `--auto-repair`) triggers safe, backed-up targeted repairs automatically. You can also run standalone MP4/episode audits anytime via `.venv/bin/vagent aesthetic <folder> --lang zh [--auto-repair]`, or open the interactive **Remotion-style local timeline previewer** in your browser via `.venv/bin/vagent studio preview <folder> --lang zh` (live 3D robot + stage + HTML5 sky overlay + scrubber + audio + `R` hot-reload).
   - **Inspect the exported `qa_frames_<lang>/*.png` frames visually BEFORE running the full 30fps render** — fix any cover/subtitle clipping, layout crowding, or degraded Manim script right here while iteration takes 15 seconds instead of 4 minutes!
   - Once `--qa-frames` passes cleanly (`0` 🔴 errors) and the inspected frames look sharp, run `.venv/bin/python -m robotfilm.robot_story <folder>` in the background (~3–4 min) and confirm `robot2/review/sky_recovery_<lang>.json` reports `"degraded": false`.
   - Spot-check 2–3 extracted frames from the final MP4 with `ffmpeg` to confirm the final muxed output matches the pre-render QA frames.
5. **Report** as in 2S steps 4–6 (QA items, script files, videos, publishing overview and topics), and state plainly that you inspected extracted frames (motion smoothness is for the user to judge).

## 2G. `～GRACE` style (opt-in: HyperFrames + HFKit full-screen editorial)

Only use this style when the user explicitly requests `～GRACE` / `~GRACE` / `GRACE` (never override the default **Robot** style unless asked). `～GRACE` shares Vagent's exact voiceover, verbatim script check, publishing notes, and folder tidying, while replacing the visual renderer with `hyperframes_stage` (`<vagent>/grace/bridge.py` + bundled `grace/kit/hf-motion-kit.{js,css}`).

1. **Shared Step 1 (Storyboard & Vagent Voiceover).**
   - Follow Step 1 of **2R** verbatim: save `script_zh.txt` / `script_en.txt`, author `storyboard.json` (grouped into 4–6 clean `act` names), pass `vagent episode check <folder> --phase pre-tts`, and run `.venv/bin/python -m story.render <folder> --stills` to synthesize `build/voice*.wav` and `timeline*.json` (locked CosyVoice 2 `cv2:me` + Kokoro `am_michael`).
2. **Scaffold the `～GRACE` HyperFrames project (`grace_<lang>/`).**
   - Run `.venv/bin/python -m grace.bridge scaffold <folder> --lang zh` (and `--lang en` for Chinese sources).
   - This copies bundled `gsap.min.js`, `hf-motion-kit.js`, `hf-motion-kit.css`, local SFX, and `voice.wav`, auto-generates Whisper-synced `compositions/g-captions.html` (zero orphan wraps), and writes `acts_timing.json`.
3. **Author bespoke `1080×1920` editorial scenes using `HFKit`.**
   - Keep all readable text inside the universal 9:16 safe zone (`x ∈ [120, 888]` above `y=840`, narrowing to `x ≤ 780` below `y=840`, `y ∈ [288, 1248]`, font size `≥ 28px` after any `scale`), use bundled fonts only (`Inter`, `Outfit`, `JetBrains Mono` + generic `sans-serif` — never name `"PingFang SC"` in CSS), deterministic GSAP `fromTo` (`immediateRender: false` on repeated targets), and `data-hold` on closing holds > 3s.
   - **Anti-freeze kinetic rule (CRITICAL)**: Read every shot timestamp in `acts_timing.json` and choreograph reveals/motion across the **entire duration** of each act. **NEVER finish all tweens in the first 2 seconds and leave a 10–30s scene frozen.** Long acts (>10s) MUST drive a continuous visual process (e.g., orbiting flywheel, ticking tabular counter, compressing distance bar, live dual-curve trace, or shot-synced progressive beats).
   - **Tonal rhythm & transitions**: Alternate at least 3 distinct surfaces across acts (`hf-surface-paper` → crisp white grid / `hf-surface-dots` → twilight or `hf-surface-dark-grid`) with `HFKit.seamBlurExit` at the end of every non-final act — **never reuse one identical beige background across all scenes**.
   - **Signature HFKit beats + micro-SFX**: Actively use at least 3 distinct `window.HFKit` modules (`editorialClipReveal`, `comboBarTrendChart`, `branchingTreeReveal`, `cursorCorrectionBeat`, `spatialReflowStage`) AND wire 5–10 subtle local `<audio>` SFX (`assets/sfx/{pop,click,whoosh-short,chime,impact-bass-1}.mp3`, `data-volume="0.20"`–`"0.25"`) in `index.html` alongside `assets/voice/voice.wav`. Never place decorative lines or glowing circles directly over readable text.
4. **7-Gate Check, Visual QA, and Render.**
   - Run `.venv/bin/python -m grace.bridge check <folder> --lang zh` and fix all errors/warnings until `ok: True` (`0 errors, 0 warnings` across `lint`, `runtime`, `layout`, `motion`, `contrast`, `craft`, `audio`).
   - Run `.venv/bin/python -m grace.bridge snapshot <folder> --lang zh --at <key_seconds>` and inspect the captured PNGs visually before rendering.
   - Optional browser preview: `.venv/bin/python -m grace.bridge preview <folder> --lang zh` (stop afterward with `--stop`).
   - Render final MP4: `.venv/bin/python -m grace.bridge render <folder> --lang zh` → writes `<folder>/grace_portrait.mp4` (and `grace_en_portrait.mp4` for English).
   - Write `publish_notes.md` and run `clean_output.py <folder> --go` (which preserves `grace*_portrait.mp4`, even alongside `robot2*_portrait.mp4` for A/B comparisons).

## 2D. Dialogue / Route B Hybrid 3D Storybook + Manim (dual-role stories)

Use `vagent dialogue` whenever the user provides a two-character dialogue script (e.g. `妈妈：` / `小明：` or `Mom:` / `Son:`) and wants a portrait `1080×1920` story video without the Robot monologue host.

- **Voice presets (`--preset mom_son` default)**:
  - **Chinese**: Mom defaults to **CosyVoice2-0.5B `cv2:mom`** (`0.98x`, `seed=42`, `instruct="请用温柔耐心、给孩子讲故事的妈妈语调表达"`, prompt in `engines/prompts/mom.{wav,txt}`; pass `--tts kokoro` for fast Kokoro `zf_008` drafts) + Son `zf_001` (`1.06x`, `+2.2st`, auto-upgrading to `cv2:son` if `engines/prompts/son.{wav,txt}` exist).
  - **English**: Mom `af_heart` (`0.94x`) + Son `am_liam` (`0.88x`, `0.0st`, crisp unwarped clarity).
- **Reusable 3D Storybook Asset Library & Templates (Route B)**:
  - Inspect available `.glb` props (`three_robot/storybook_assets/`) and built-in Three.js templates (`bedroom_shadow`, `night_walk`, `study_desk`) via:
    ```bash
    .venv/bin/vagent dialogue assets
    ```
  - Drop any additional `.glb` prop into `three_robot/storybook_assets/` and reference it via `--hero-prop <file>.glb` (or `/storybook_assets/<file>.glb` inside an episode-local `storybook_3d.html` override).
- **End-to-end commands**:
  ```bash
  # 1. Scaffold Route B Hybrid (Three.js 3D Storybook -> xfade -> Manim Explanation)
  .venv/bin/vagent dialogue scaffold <script.md> --out output/<slug> \
      --preset mom_son --mode hybrid --storybook bedroom_shadow --hero-prop toy_dino.glb --workers 3

  # 2. (Optional) Customize Part 2 Manim illustrations in dialogue_manim_<lang>.py
  #    or override Part 1 3D stage with an episode-local storybook_3d.html

  # 3. Render with 3-worker parallel WebGL + Manim auto-stitch + speaker-badged borderless subtitles
  .venv/bin/vagent dialogue render output/<slug> --lang zh --workers 3
  # Add `--mode manim` anytime to render pure full-screen Manim without Part 1 3D.
  ```
- Inspect `<folder>/build/dialogue_qa_grid*.png` visually before tidying with `clean_output.py <folder> --go` (which automatically preserves `dialogue_portrait.mp4` and `dialogue_en_portrait.mp4`).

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

The final episode folder keeps only the language-routed script texts, the phone-native portrait videos,
`publish_notes.md`, and the auto-generated `derivatives/` folder (15–25s viral highlight clips + 2 high-CTR
cover variants per language). After a successful `$make-video` render and QA, run the cleanup automatically;
heavy intermediate caches (`three3d_cache_*`, `three3d_stage_cache_*`, `manim_cache_*`) and all other temp files
go to the system Trash.

- **Global TTS cache safety**: Vagent's per-sentence global audio cache lives in `<vagent>/.cache/tts/` (outside `output/`) and is **never** deleted by `clean_output.py` — re-running `story.render` on an existing script hits the global cache in ~0.1s;
- **Optional `--keep-audio`**: pass `--keep-audio` when you expect further visual/animation tweaks on an episode and want to keep `build/voice*.wav`, `build/voice_review_zh.json`, and `timeline*.json` in place while trashing large 3D/Manim PNG frame caches;
- if a full rerender is needed from a clean deliverable-only folder, restore from Trash or re-run `story.render` (hits `.cache/tts/` in ~0.1s);
- at the start of a new `/make-video`, tidy every earlier episode folder that still holds extra files.

```bash
python3 "<this skill's base directory>/clean_output.py" <vagent>/output --go              # keep only publishable deliverables; move all other files to Trash
python3 "<this skill's base directory>/clean_output.py" <folder> --go --keep-audio        # also preserve build/voice*.wav + timeline*.json for fast visual re-renders
```

Report paths accordingly: after tidying, the videos sit at `<folder>/robot2_portrait.mp4` etc., not in `robot2/`.

## Rules

- Do not change the script's core points. In the story/robot style the narration is the script word for word;
  in the classic style the tool may make light Chinese edits for smooth narration and lists every one in
  `report.md`; point them out.
- Numbers in the visuals come only from the script; never add data.
- Do not publish, upload, or fill in any platform form, even if asked in passing: give the user the
  files and the publish notes to post themselves.
- For many scripts at once in the classic style, suggest the inbox instead: drop `.txt` / `.md` files into
  `<vagent>/inbox/` and run `<vagent>/.venv/bin/vagent watch` (status in `inbox/STATUS.md`).


### Numbered series and final checks

For a single Markdown file with headings like 第1集：主题——副标题, 第一集：主题 or Episode 1: Topic, run from the repository root.

    .venv/bin/vagent episode series scripts.md --out output/series-example --plan
    .venv/bin/vagent episode series scripts.md --out output/series-example --archive

The default queue handles both languages. Use --lang zh or --lang en for a single language, --en-script episodes-en.md for aligned English copy, and --retries 1 for one retry per failed job. The same command resumes series.json, rechecking each film, clip and both cover files. Use a new directory for revised scripts. The series review page is 分集审片.html. Check the OPEN, BEFORE, AFTER and END frames in robot2/review/final_*.jpg. Scene similarity, possible caption overlap and low diagram change are review cues and require visual judgment.

The CLI keeps storyboard.json, beats.py, both animation scripts, subtitles and selected review reports. Use --keep-audio for reusable narration and timelines. Paths in highlight_meta_*.json resolve relative to that file. To repair pre-existing metadata in an archived series without moving media, run python3 skill/make-video/clean_output.py output/series-example --repair-metadata.
