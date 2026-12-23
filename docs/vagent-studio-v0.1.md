# VAgent Studio V0.1

## Architecture

`vagent studio run` is a bounded coordinator, not a replacement renderer and not five autonomous agents.

```text
script file
   ↓ ScriptAdapter
StudioTask + studio_state.json
   ↓ Visual/Voice/Motion adapter (existing pipeline or offline story adapter)
MP4 + storyboard + timeline
   ↓ CriticAdapter
quality_critic_*.json + quality_critic_*.md
```

The contracts are `ScriptAdapter`, `VisualAdapter`, `VoiceAdapter`, `MotionAdapter`, and `CriticAdapter` in `src/vagent/studio/adapters.py`. V0.1 combines the existing stages in two replaceable adapters:

* `offline`: local procedural `story.render`, no LLM call; useful for smoke tests and free/local operation.
* `existing`: calls the existing `vagent.pipeline.run_script`; it requires `--allow-llm` because the configured storyboard planner may invoke Claude Code.

## State and recovery

Each task directory contains `studio_state.json` with the script's task ID, progress, attempts, artifacts, errors and SHA-256 digests in `stage_outputs`. Studio reuses a completed stage only for the same script and only if its recorded outputs still match. Changing the script or losing a final MP4 reruns production and review. Losing just a report reruns review. Legacy completed tasks without digests rebuild once on the next run.

Production must write a nonempty final MP4 in the project root or an episode directory such as `part1/`. Studio passes the current run's videos to the critic grouped by episode. The critic must write a JSON object in `quality_critic_<video-stem>.json` for each final. A single video can also use `quality_critic.json`. Studio tracks Markdown reports written alongside the JSON. Existing unrelated files, intermediate clips and partial outputs from failed attempts cannot complete a stage.

Each stage has at most one retry by default (`--max-retries 0|1`). Rebuilding a previously successful stage starts a fresh attempt budget. Adapters may overwrite their own output filenames when rebuilding. Use a separate output folder to retain an earlier edition.

## Interfaces and provider boundary

The interfaces are Python protocols, so a future Codex worker, local model, remote model, or human approval adapter can replace the default implementation. V0.1 does not make any paid API call by itself. The `existing` backend only becomes eligible to call the configured LLM after an explicit `--allow-llm` flag.

## Real smoke test

```bash
PYTHONPATH=src .venv/bin/vagent studio run tests/fixtures/studio_short.txt \
  --out output/2026-11-17_studio-short-v2 --backend offline
```

This produced `story_portrait.mp4`, `studio_state.json`, and `quality_critic_story_portrait.{json,md}`. The MP4 is 1080×1920 H.264/AAC and approximately 14 seconds long.

## Current limits

The offline planner is intentionally simple and only demonstrates the orchestration boundary; it does not match the full LLM storyboard quality. The existing backend still has the current pipeline's model dependency and global cache behavior. Visual semantics and missing motion remain critic `unknown` without a multimodal model. No Codex worker process is dispatched in V0.1; the adapter boundary is ready for that next step.
