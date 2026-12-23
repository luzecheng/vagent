# Legacy Styles & Numbered Series Queues

## Frozen Legacy Styles (Only When Explicitly Requested; Never Offer)

- **Story (`线条人` / `一笔` / `原来的故事版`)**: Frozen. See `story/README.md`. Flow: `.venv/bin/python -m story.render <folder> --draft` → user confirms → `.venv/bin/python -m story.render <folder>` → outputs `story_portrait.mp4` / `story_en_landscape.mp4`, `qa*.md`, covers. Keep `story/` intact (Robot depends on it for narration/timing). Finish approved cuts via `SKILL.md` Section 3.
- **Classic (`原来的风格` / `信息图` / `经典版`)**: Frozen. Run `.venv/bin/vagent run <file>`: exit `0` → read `report.md` (report 🔴/🟡 items, light Chinese edits, durations, paths); exit `3` → read `questions.md`, explain choices and rerun; other → read last `run.log.jsonl` entry. For batch classic scripts, drop files into `inbox/` and run `.venv/bin/vagent watch` (`inbox/STATUS.md`). Finish approved cuts via `SKILL.md` Section 3.
- **Whiteboard**: Removed (no code). Do not offer or run.

## Numbered Series Queue (Robot Multi-Episode Markdown)

For a single Markdown file with headings like `第1集：主题——副标题`, `第一集：主题`, or `Episode 1: Topic`:

```bash
.venv/bin/vagent episode series scripts.md --out output/series-example --plan
.venv/bin/vagent episode series scripts.md --out output/series-example
```

- Defaults to both languages; use `--lang zh` / `--lang en` for one language, `--en-script episodes-en.md` for aligned English copy, and `--retries 1` for retries.
- Resumes via `series.json` and writes `分集审片.html`. Visually inspect `OPEN`, `BEFORE`, `AFTER`, and `END` frames in `robot2/review/final_*.jpg`. Use a new directory for revised scripts.
- Completed episodes deliver automatically once requested languages pass (`--archive` only to revisit selected completed episodes). Series episode folders stay in place under the series directory so `series.json` can resume cleanly.
- Legacy derivative path repair only: `.venv/bin/python skill/make-video/clean_output.py output/series-example --repair-metadata`.
