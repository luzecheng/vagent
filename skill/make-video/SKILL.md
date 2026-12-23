---
name: make-video
description: Turn a supplied script into a phone-native portrait video with local vagent. Use VAgent Animation Studio for full 3D animated stories. Automatically routes single-speaker knowledge/commentary scripts to the local personal voice and live-action presenter pipeline and two-character dialogue story scripts (e.g. 妈妈：/小明： or Mom:/Son:) to the Route B Hybrid Dialogue pipeline (Three.js 3D Storybook + Manim), preserving Chinese and English script texts, videos, and publish overview/topics locally. Also supports ～GRACE, 「一笔」, and classic styles when explicitly requested. Use when the user invokes $make-video or asks to make / render / produce a video from a script (调用vagent、文稿做成视频、出片、做视频号视频).
---

# /make-video

Produce videos locally with `vagent`. Keep finished videos and editable project files local — never upload or publish without an explicit request.

## 0. Locate `vagent`

This skill lives at `<vagent>/skill/make-video` (symlinked into `~/.claude/skills`, `~/.codex/skills`, and `~/.agents/skills`). Always resolve `<vagent>` from this skill's real path (never separate worker clones or nested worktrees):

```bash
cd "<this skill's base directory>" && cd "$(pwd -P)/../.." && pwd
```

If `<vagent>/.venv/bin/vagent` is missing, do not install anything automatically — tell the user the three setup steps (`git clone https://github.com/luzecheng/vagent`, `cd vagent`, `./install.sh`) and wait.

## 1. Pick Route & Read ONLY the Matching Reference

Route automatically by input type, then read **only** that route's reference file before executing:

| Request / Script Type | Route | Reference to Read |
|---|---|---|
| Full 3D animated stories & original series (`《卷卷照相馆》`, `《荒野之心》`, 3D 故事动画 — takes priority even when dialogue is present) | **VAgent Animation Studio** | [references/animation-studio.md](references/animation-studio.md) |
| Single-speaker knowledge / commentary / news script (default) | **`ACTOR = "real_pip"`** · Chinese with the owner's voice clone and a continuous MuseTalk inset · English with Kokoro and no presenter | [references/robot.md](references/robot.md) |
| Two-character dialogue story (`妈妈：` / `小明：` / `Mom:` / `Son:`) | **Dialogue / Route B Hybrid** | [references/dialogue.md](references/dialogue.md) |
| Explicit request for `～GRACE` / `~GRACE` / `GRACE` | **`～GRACE` Editorial** | [references/grace.md](references/grace.md) |
| Explicit request for legacy `一笔` / `经典版`, or numbered multi-episode Robot series Markdown | **Legacy / Series Queue** | [references/legacy.md](references/legacy.md) |

For new solo lessons, follow the [real presenter guide](../../docs/real-pip.md) and keep `REAL_PIP["presence"] = {"zh": "always", "en": "off"}`. In Chinese, use the local voice clone and show the uninterrupted take from `presenter_46s_v1` in the lower-left circle on every frame. Keep the circle visible during pauses and at the end. In English, use local Kokoro `am_michael` with centered, full-width captions and no presenter assets. Use `REAL_PIP["background"] = "alpine_lake"` for the animated lake from the second knowledge episode. Stage original illustrations for each new script. Set `REAL_PIP["lip_sync"] = {"zh": "musetalk", "en": "off"}` and verify that MuseTalk processed every Chinese frame. Only `cutaways` honors `hide` and the 90% visibility rule. Older projects without `presence` keep that behavior. Deliver each edition under `vagent/output` like a robot episode. Keep explicit robot requests, animation casts and dialogue routes separate.

## 2. Script & Language Rules

- **Source script**: If the user pasted text, save it verbatim to `<vagent>/scripts/<short-name>.txt` (do not edit wording). If the user gave a file path, use it as is. If no script was provided, ask for it — do not invent one.
- **Language deliverables (default unless overridden)**:
  - **《荒野之心》** takes precedence over the source-language defaults below. Produce separate Chinese and English widescreen editions at 1280×720 / 30 fps. Use local Kokoro for all English narration and dialogue. Keep the English project beside the Chinese project with the suffix `-EN`. Deliver both videos and one bilingual Markdown document together. See the [series guide](../../docs/wild-adventure.md).
  - **Chinese source** → produce both Chinese (`1080×1920`) and English (`1080×1920`) videos with single-language subtitles, keep `script_zh.txt` and `script_en.txt` in the project, and deliver both videos with one bilingual Markdown file in the same folder.
  - **English source** → produce only the English video and English publishing copy.
  - **Multi-chapter scripts** → keep chapters in one parent folder; render per-chapter episodes or concatenate with verified subtitles per request.
- **Spoken-English transcreation standard (Chinese → English)**:
  - Sound like a sharp native creator talking to a friend (YouTube Short / podcast) — never a stiff word-for-word translation or corporate memo.
  - Use natural contractions (`don't`, `it's`, `you're`, `that's`), direct `"you"`/`"we"`, crisp everyday verbs, and short spoken beats (6–16 words/shot). Avoid essay transitions (`Furthermore`, `Therefore`, `Moreover`, `In conclusion`) and robotic `First... Second... Third...` calques.
  - Preserve the author's exact thesis, sequence, stance, and numbers; never fabricate facts or stats. Fix all `SB011` warnings from `vagent episode check --phase pre-tts`.

## 3. Automatic Local Delivery & Cleanup (Mandatory on Every Finished Cut)

Finish every completed episode, redub, or translated edition before reporting success:

1. **Review new videos before delivery.** Follow [video review](../../docs/video-review.md). For widescreen series, check the approved preview and current mix with `.venv/bin/vagent video-review "$project" --stage preview --lang zh` before the full render. Review the actual finished MP4 with sound using `.venv/bin/vagent video-review "$project" --lang zh`. For English, use `--lang en` at both stages. Require two consecutive clean passes on each current file. Use an authorized service or submit actual local observations with `--template` and `--submit`. Missing, failed or stale reviews block delivery. Preserve route-specific QA. Leave past releases untouched.
2. **Prepare reviewed publishing copy**: Write `publish_notes.md` (single cut or shared copy) or `publish_notes_zh.md` / `publish_notes_en.md` (separate languages) with title, key quote, description, and hashtags. Preserve hand edits; never use placeholders or another episode's copy.
3. **Run the local finalizer** from `<vagent>` targeting only this episode (omit `--go` for a dry-run plan):
   ```bash
   .venv/bin/python skill/make-video/clean_output.py "$project" --go
   ```
   - Use `--zh <relpath>` / `--en <relpath>` when multiple cuts exist, `--label <name>` for a named variant, and `--no-clean` to keep scratch files.
   - Finish both language reviews before delivery. For every bilingual episode, link `中文版.mp4`, `英文版.mp4` and one bilingual `发布文案.md` directly in the same episode folder under `output/视频成品/`. Put Chinese first and English second. For **《荒野之心》**, run the command once from the repository with either project.
   - For a single-language release, link `视频.mp4` and `发布文案.md` in its language folder. Local delivery uses APFS copy-on-write clones when available.
   - Keeps a single editable copy (no triple duplication): moves standalone Robot/Dialogue/GRACE/Story projects into `output/制作工程/`, while keeping Animation-Studio and series-queue projects in place.
   - After verification, moves only allow-listed disposable caches (render logs, `.pyc`, Manim `_media_*`, temp mix WAVs, recognized frame caches) to system Trash. Never scan earlier episodes, delete whole `build`/`proof`/`frames`/`thumbs` folders, or permanently delete files.

## 4. Global Rules

- **Truthfulness**: Never alter the script's core claims; all visual numbers must come strictly from the script.
- **No auto-publishing**: Never upload or fill platform forms; hand over local files and copy for the user to post.
- **Clean standalone commands**: Invoke `.venv/bin/vagent` and `.venv/bin/python` directly without inline env vars or shell chains (`&&`, `;`, redirections) so CLI allowlists match cleanly across runs.
- **Voice API boundary**: For Doubao TTS, send only narration text and delivery directions; check free allowance and stop on failure.
