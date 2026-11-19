# 计划：Episode 契约与 `vagent episode check`（v1）

- 日期：2026-11-16
- 执行方式：`/execute-plan plans/2026-11-16-episode-check.md`
- 预计：约 2–2.5 个工作日（每个 WI 单独估计）
- 边界：只服务 **机器人版 + SVG 图解** 这一条默认路径；旧风格冻结，不新增功能、不新增校验；不联网、不发布。

## 目标形态（2026-11-16 用户定稿）

**以后只维护一条出片路径：机器人版 + SVG 图解。** 中文竖屏、英文横屏，配音/字幕沿用现状。
其它风格（经典版、一笔故事版、白板版）不再作为产品方向：有用的共享模块保留，不再新增功能；
没有用的文档和入口逐步移除。删除任何代码之前，先经用户确认。

**现状与目标的两处差距（本计划要覆盖）：**

1. **SVG 图解在代码里还不是默认。** `robotfilm/robot_story.py:932` 的 `--svg-diagrams` 是
   `store_true`，默认关闭；现在靠 `SKILL.md` 的文字要求让模型记得加这个参数。模型一换
   （Claude → DeepSeek）或漏读一句，最终形态就静默消失。→ WI-9 把它改成代码默认。
2. **大多数期数没有显式图解计划。** 7 个 `storyboard.json` 里只有
   `2026-11-15_…_app_story_53s_v1`（4/4 镜头）写了 `diagram_zh/en`；其余 0 个镜头有，
   渲染时靠 `svg_diagrams.auto_plan()` 的关键词回退。→ WI-4 的 `SVG002` 先把这些标成 🟡，
   把“显式图解”逐步变成契约（下一轮再升级为必填）。

## 背景（为什么做）

默认出片流程目前靠 `skill/make-video/SKILL.md` 里的文字规则，加上每期由模型现写的
`storyboard.json` 和 `robot2/beats.py`。缺字段、道具数不对、镜头 id 对不上、旁白被改过一个字，
这些问题现在要到 TTS 之后、甚至渲染中途才暴露。

本计划先做最便宜的一步：**在任何花钱的步骤之前，把这一期的输入检查一遍**，并用中文说清楚
哪里不对。它不改变成片画面，只让错误提前出现。

## 设计决定（执行时不要自行改变）

**D1. 不新增“第二真相源”。** 用户编辑的仍然是 `storyboard.json` 和 `beats.py`；`EpisodeSpec`
只是内存里的校验模型。`SPEC_VERSION = 1` 写进 `--json` 输出。清单文件 `episode.json` 不在本计划内。

**D2. `beats.py` 只读语法树，绝不执行。** 用 `ast.parse` 读取模块级赋值；不 `import`、不 `exec`、
不 `eval`。这是本计划的安全底线，测试里要用“导入时会写文件”的 beats.py 证明它没有被执行。

**D3. 错误分级。**
- 🔴 `error`：这一期不能渲染，必须修。
- 🟡 `warn`：可以渲染，但值得看一眼。
- ℹ️ `info`：只是提示（例如 timeline 还没生成）。
- `--strict` 只把“会阻止重新渲染”的 warn 升级为 error（v1 只有 `SCRIPT001`）；其它 warn 不升级，
  避免把“中文单语期数”这类正常情况误判为错误。

**D4. 复用现有单一真相源，不复制清单。**
- 场景名：`story.scenes.NAMES`
- 姿态名：`robotfilm.poses.POSES`（惰性导入；导入失败降级为一条 warn，不阻塞）
- 机器人素材：`robotfilm.series_assets`
- 旁白逐字一致：`story.narrate.check_script`
- 道具数量：`PROP_SHEET_COUNT = 9` 从 `robotfilm.series_assets` 取

**D5. 不改渲染行为。** 两个渲染器只加一个前置调用；校验器只读文件，不写文件、不改参数、不加跳过开关。

**D6. 旧期数的已知例外。** `output/2026-11-13_ai-direction-robot/storyboard.json` 的 `script`
指向 `/private/tmp/vagent-ai-direction.txt`，文件已不存在。默认报 🟡；`--strict` 和渲染前检查把它
当 🔴，因为重新渲染会失败。不要为了让这条通过而放宽规则。

## 工作项

### WI-1: 给 pytest 限定范围（约 10 分钟）

**Status:** DONE — 2026-11-16
**Changed:** pyproject.toml, pyproject.toml.bak-20261116
**Verified:** `.venv/bin/python -m pytest -q --collect-only`（286 collected，0 error）

**目标**：`pytest` 不再扫描 `engines/`（第三方 CosyVoice）和 `output/`，收集阶段 0 error。

**改动**：`pyproject.toml`（配置，不是代码）。

**步骤**：
1. 备份并核对（两个哈希必须一致，再往下）：
   ```bash
   cd /Users/luzhongliang/vagent
   cp pyproject.toml "pyproject.toml.bak-$(date +%Y%m%d)"
   shasum -a 256 pyproject.toml "pyproject.toml.bak-$(date +%Y%m%d)"
   ```
2. 在 `pyproject.toml` 末尾添加：
   ```toml
   [tool.pytest.ini_options]
   testpaths = ["tests"]
   norecursedirs = ["engines", "output", ".venv", "models", "inbox"]
   ```
3. 验证：
   ```bash
   .venv/bin/python -m pytest -q --collect-only
   ```
   期望：只收集 `tests/` 下的用例，0 error。

**注意**：这是本计划唯一改配置的 WI，不要动其它配置。

---

### WI-2: 定义契约模型（约 2 小时）

**Status:** DONE — 2026-11-16
**Changed:** src/vagent/episode/__init__.py, src/vagent/episode/spec.py, tests/test_episode_spec.py
**Verified:** `.venv/bin/python -m pytest tests/test_episode_spec.py -q`（7 passed）

**新增**：`src/vagent/episode/__init__.py`、`src/vagent/episode/spec.py`

**内容**：
- `SPEC_VERSION = 1`
- pydantic v2 模型（`extra="allow"`，默认值与渲染器现有容错一致）：
  - `Shot`：`id: int`、`narration: str`、`scene: str`、`act: str = ""`、
    `narration_en: str = ""`、`quote: str = ""`、`quote_en: str = ""`、
    `highlight: list[str] = []`、`highlight_en: list[str] = []`、
    `params: dict = {}`、`visual: str = ""`、`hold: float = 0`
  - `Storyboard`：`title: str = ""`、`script: str = ""`、`scenery: bool = False`、
    `shots: list[Shot]`（至少 1 个）
  - `Beat`：`walk: float = 0`、`leave: float = 0`、`enter: bool = False`、
    `still_open: bool = False`、`pose: str | None = None`、`actions: list[dict] = []`、
    `stations: list[dict] = []`
  - `Beats`：`props: list[str]`、`beats: dict[int, Beat]`、`flags: dict[str, object]`
- `load_storyboard(path: Path) -> Storyboard`：读 JSON；JSON 语法错误转成中文 `ValueError`。

**不要**：不要新增 storyboard 文件格式；不要让 `extra="allow"` 变成“什么都放过”——必填字段仍要检查。

**测试**：`tests/test_episode_spec.py`
- 最小合法 storyboard 通过；
- 未知字段被保留；
- 缺 `shots`、`id` 不是整数、`narration` 不是字符串 → 中文报错；
- 默认值符合渲染器现状（`params`、`highlight` 可以省略）。

**验证**：`.venv/bin/python -m pytest tests/test_episode_spec.py -q`

---

### WI-3: `beats.py` 静态解析（约 2–3 小时）

**Status:** DONE — 2026-11-16
**Changed:** src/vagent/episode/beats_ast.py, tests/test_episode_check.py
**Verified:** `.venv/bin/python -m pytest tests/test_episode_check.py -q`（解析部分 7 passed）

**新增**：`src/vagent/episode/beats_ast.py`

**内容**：
- `parse(path: Path) -> ParsedBeats`，字段：`props`、`beats`、`flags`、`dynamic: list[str]`、`error: str | None`。
- 用 `ast.parse`；只读取模块级赋值；支持：
  - 字面量：`str / int / float / bool / None / list / tuple / dict / set`
  - `dict(...)` 调用（现有 beats 的写法）
  - 负数字面量
  - `lambda` / `Name` / `Attribute` 作为动态值（记录到 `dynamic`，不报错）
- `BEATS` 必须是 `dict` 字面量或 `dict(...)`；键必须是整数。
- 遇到 `BEATS.update(...)`、推导式、循环、条件赋值等无法静态求值的写法 → 在 `dynamic` 里记一条，
  深层检查跳过，不执行。
- **绝不** `import` / `exec` / `eval` `beats.py`。

**测试**（放在 `tests/test_episode_check.py` 的解析部分）：
- 字面量版和 `dict(...)` 版都能读；
- `lambda` pose 被接受；
- `BEATS.update` 产生一条 warn（不是 error）；
- **不执行测试**：`beats.py` 顶层写 `open("sentinel", "w").write("x")`，解析后 sentinel 不存在。

**验证**：`pytest tests/test_episode_check.py -q`

---

### WI-4: 校验器（约 3–4 小时）

**Status:** DONE — 2026-11-16
**Changed:** src/vagent/episode/check.py, tests/test_episode_check.py
**Verified:** `.venv/bin/python -m pytest tests/test_episode_check.py -q`（44 passed）

**新增**：`src/vagent/episode/check.py`

**接口**：
```python
@dataclass
class Issue:
    level: str      # "error" | "warn" | "info"
    code: str       # 下表的编号
    message: str    # 中文，直接给用户看
    where: str = "" # 文件 / 镜头

@dataclass
class Report:
    folder: Path
    phase: str
    spec_version: int
    issues: list[Issue]

def check_folder(folder: Path, phase: str = "auto", strict: bool = False) -> Report
def format_text(report: Report) -> str
def format_json(report: Report) -> dict
```

**检查表**：

| code | 级别 | 规则 |
|---|---|---|
| SB001 | error | `storyboard.json` 不存在或不是合法 JSON |
| SB002 | error | `shots` 缺失或为空 |
| SB003 | error | 镜头 `id` 重复或不是整数 |
| SB004 | error | 镜头缺 `narration`，或不是字符串 |
| SB005 | error | `scene` 不在 `story.scenes.NAMES` |
| SB006 | error | `params` 存在但不是对象 |
| SB007 | warn | `quote` / `highlight` 不是该镜头 `narration` 的子串 |
| SB008 | warn | 英文只覆盖部分镜头（`narration_en` 有缺，但不是全缺） |
| SCRIPT001 | warn（strict 时 error） | `script` 路径设置了但文件不存在 |
| SCRIPT002 | error | 所有 `narration` 拼起来 ≠ 原稿（逐字） |
| BEATS001 | error | `beats.py` 语法错误 / 无法静态读取 |
| BEATS002 | error | `PROPS` 不是 9 个唯一字符串 |
| BEATS003 | error | `BEATS` 的键与镜头 `id` 不一致（缺或多） |
| BEATS004 | error | 某个 `BEATS` 值不是对象，或 `walk` / `leave` 为负 |
| BEATS005 | error | station 的 prop 名不在 `PROPS` |
| BEATS006 | error | station 的 `x` 不在 0–1，或 `height` ≤ 0 |
| BEATS007 | error | `pose` 是字符串但不在 `robotfilm.poses.POSES` |
| BEATS008 | error | `actions` 的 `duration` ≤ 0 |
| BEATS009 | warn | 有动态写法，深层检查跳过 |
| BEATS010 | error | 有 `beats.py` 但没有 `storyboard.json` |
| BEATS011 | error | station 的 `out` 不是镜头 id，或 `after` 不是已有 station 的 key |
| BEATS012 | error | `hold` 不是 `(prop, height, from_s)`，或 prop 不在 `PROPS` |
| ASSET001 | error | 有 `beats.py` 但 `robot2/frames/道具图_v1.png` 不存在 |
| ASSET002 | error | 机器人素材缺失（`series_assets.REQUIRED_ROBOT_ASSETS`） |
| TL001 | error | `timeline` JSON 读不了 |
| TL002 | error | `duration` ≤ 0 |
| TL003 | error | `timeline` 的镜头 id 与 storyboard 不一致 |
| TL004 | error | 某镜头 `end` ≤ `start` |
| TL005 | error | 字幕 `start/end` 超出 `[0, duration]` 或倒序 |
| VOICE001 | error | 有 `timeline` 但 `build/voice*.wav` 不存在 |
| SVG001 | error | 镜头有 `diagram_zh/en` 时字段不合法（`kind` / `motif` / `labels` / `icons`） |
| SVG002 | warn | 镜头没有显式 `diagram_*`，渲染时会退回 `auto_plan()` 的关键词猜测 |

**阶段**：
- `pre-tts`：storyboard、script、beats、素材；不要求 timeline / voice。
- `pre-render`：以上 + timeline + voice。
- `auto`：存在什么查什么；timeline 缺失是 `info`。
- `strict=True`：只把 `SCRIPT001` 升级为 error（见 D3）。

**复用**：
- `story.narrate.check_script`（逐字一致）
- `story.scenes.NAMES`（场景名）
- `robotfilm.series_assets`（素材、9 个道具）
- `robotfilm.poses.POSES`（姿态名；`try/except ImportError` → warn，不阻塞）
- `vagent.render.icons.names()`（SVG 图标名）
- `src/vagent/plan/schema.py` 的 `DiagramModel` 规则（`kind` / `motif` / `labels` ≤ 3 / `icons` ≤ 3）作为
  `SVG001` 的参照；只复用规则，不要复制整个文件

**SVG 检查细则**（`diagram_zh` / `diagram_en` 存在时）：
- `kind` ∈ {flow, questions, cycle, trend}；
- `motif` ∈ `DiagramModel` 的 motif 列表（未知值给 warn，不阻塞）；
- `labels` 1–3 条，每条 ≤ 12 个字符（与 `svg_diagrams._shown` 的截断一致）；
- `icons` ≤ 3 个，且都在 `vagent.render.icons.names()` 里；
- `labels` 里出现的数字必须能在该镜头的 `narration` 里找到（数据红线，规则同 `plan/schema.py`）。
- 没有 `diagram_*` 时只给 `SVG002` warn，不算 error（现有期数大多数属于这种）。

**实现注意**：
- 导入 `story` / `robotfilm` 前，把 `configmod.PROJECT` 临时加入 `sys.path`，退出时恢复。
  这是打包问题修复前的桥，不要扩大成永久 hack。
- 不写任何文件。
- 错误信息带文件名和镜头号；中文，不用行话。

**测试**：每个 error code 至少一个反例；一个合格 fixture 全过。
**验证**：`.venv/bin/python -m pytest tests/test_episode_check.py -q`

---

### WI-5: CLI（约 2–3 小时）

**Status:** DONE — 2026-11-16
**Changed:** src/vagent/cli.py, tests/test_episode_check.py
**Verified:** `.venv/bin/python -m pytest tests/test_episode_check.py -q`（45 passed）

**改动**：`src/vagent/cli.py`

**新增**：
```
vagent episode check <folder> [--json] [--strict] [--phase auto|pre-tts|pre-render]
```

- 默认 `--phase auto`。
- 默认输出 `format_text`；`--json` 输出 `format_json`。
- 退出码：`0` 无 error（可有 warn）；`1` 有 error；`2` 文件夹或 JSON 读不了。
- 与现有 `vagent check`（重跑 QA）区分：新命令是 `vagent episode check`，不要改旧 `check`。

**测试**：调用 `cli.main([...])` 断言退出码和输出；`--json` 可解析；`--phase pre-render` 在缺 timeline 时报错。
**验证**：pytest + 手动跑一条真实期数。

---

### WI-6: 真实期数回归（约 2–3 小时）

**Status:** DONE — 2026-11-16
**Changed:** src/vagent/episode/check.py（英文高亮/金句改按英文旁白比对；警告按镜头合并）, tests/test_episode_check.py
**Verified:** `.venv/bin/vagent episode check` 跑 7 期：6 期 exit 0；1 期（53 秒试验版）3 个真实 error，见下表

**目标**：在 7 个已有期数上跑通，修掉误报。

**样本**：
- 机器人：`2026-11-13_ai-direction-robot`、`2026-11-15_每个人都应该打开CLI这扇门`、
  `..._app_story_v2`、`..._app_story_53s_v1`
- 故事：`whiteboard_cli_30s`、`..._v2`、`..._v3`

**命令**：
```bash
cd /Users/luzhongliang/vagent
for d in \
  output/2026-11-13_ai-direction-robot \
  output/2026-11-15_每个人都应该打开CLI这扇门 \
  output/2026-11-15_每个人都应该打开CLI这扇门_app_story_v2 \
  output/2026-11-15_每个人都应该打开CLI这扇门_app_story_53s_v1 \
  output/whiteboard_cli_30s \
  output/whiteboard_cli_30s_v2 \
  output/whiteboard_cli_30s_v3; do
  .venv/bin/vagent episode check "$d"; echo "exit=$?"; echo
done
```

**期望**：
- 7 个全部 `exit=0`（允许 🟡）。
- 唯一已知 🟡：`2026-11-13_ai-direction-robot` 的 script 路径不存在。
- 如果出现其他 error：先判断是规则错还是期数错。规则错 → 改校验器 + 加测试；
  期数错 → 记录，不擅自改用户产出。

**完成后**：把结果填进下面的“回归记录”表。

---

### WI-7: 接进机器人渲染器（约 2–3 小时）

**Status:** DONE — 2026-11-16
**Changed:** robotfilm/robot_story.py（前置检查 + sheet 自动建目录）, tests/test_episode_check.py
**Verified:** `.venv/bin/python -m pytest tests/test_episode_check.py -q`（49 passed）；临时副本 `robotfilm.robot_story --sheet` 成功写出 zh/en 检查图

**改动**：`robotfilm/robot_story.py`（只动这一条默认路径）

**规则**：
- `robot_story.main`：`load_beats()` 之前，调用
  `check_folder(folder, phase="pre-render", strict=True)`；有 error → 打印 `format_text`，`SystemExit(2)`。
- `story.render`：**不改**。它仍是机器人流程的“配音 + 时间轴”前置步骤，但属于冻结的旧入口；
  由 `SKILL.md` 在调用 `story.render --stills` 之前先跑 `vagent episode check --phase pre-tts`。
- 惰性导入，避免循环依赖。
- **不加** `--no-check` / 跳过开关。误报就修规则。

**测试**：
- 一个坏 folder：monkeypatch 掉 `Film`，断言它没被构造、退出码 2。
- 一个好 folder：`robot_story --sheet` 仍成功（在 tmp fixture 里跑，不碰真实期数）。

**验证**：pytest + 手动 `robot_story --sheet`。

---

### WI-8: 文档与 skill（约 1 小时）

**Status:** DONE — 2026-11-16
**Changed:** README.zh-CN.md, skill/make-video/SKILL.md
**Verified:** skill 里已无白板命令；README 的 `vagent episode check … --phase pre-tts` 在真实期数上 exit 0

**改动**：
- `README.zh-CN.md`：加一小节“出片前自检”，给出命令和退出码；开头写明默认且最终形态 =
  机器人版 + SVG 图解。
- `skill/make-video/SKILL.md`：
  - 在 2R 第 1 步之前加一句：先跑 `vagent episode check <folder> --phase pre-tts`，有 🔴 就先修，再进 TTS。
  - 开头写明：默认且最终形态 = 机器人版 + SVG 图解；只有用户明确要求时才用旧风格。
  - 删掉 2W 白板一节：代码里没有 `--style whiteboard`，这是死文档。
  - 2S（一笔）和 2C（经典版）压缩成文末的“旧风格（仅明确要求时）”简短附录，不再展开完整流程；
    完整说明留在 git 历史和 `story/README.md` 里。

**验证**：人工读一遍；命令能照抄跑通；skill 里不再出现白板命令。

---

### WI-9: 让 SVG 图解真正默认（约 30 分钟）

**Status:** DONE — 2026-11-16
**Changed:** robotfilm/robot_story.py（Film 默认 + `--no-svg-diagrams`）, tests/test_robotfilm.py, tests/test_episode_check.py
**Verified:** 全量 `.venv/bin/python -m pytest -q`（385 passed，含 audit-fix 修复）；临时副本 `robot_story --sheet` 成功

**目标**：不依赖 skill 的文字提醒，机器人版一跑就带 SVG 图解。

**改动**：`robotfilm/robot_story.py`

**内容**：
- `main()` 的 `--svg-diagrams` 从 `store_true` 改为 `default=True`；
- 增加 `--no-svg-diagrams`（`action="store_false"`，同一个 `dest`），只用于调试对比，文档里标明
  “调试用，不是出片选项”；
- `Film.__init__` 的默认值也改为 `svg_diagrams=True`，保证直接调用 `Film(...)` 的测试/脚本行为一致；
- 不改 `svg_diagrams.auto_plan()` 的回退逻辑（这一轮只改默认值）。

**测试**：
- `robot_story.main` 不传参数时，构造出的 `Film.svg_diagrams is True`（monkeypatch `Film` 捕获参数）；
- 传 `--no-svg-diagrams` 时为 `False`；
- 现有 `robot_story --sheet` 用例仍通过。

**验证**：`pytest tests/test_robotfilm.py -q` + 在 tmp fixture 上跑一次 `--sheet`。

---

## 最终验收

- [ ] `vagent episode check` 在 7 个已有期数上 0 error；已知 1 条 🟡 有解释。
- [x] 每个 error code 至少一个测试反例；合格 fixture 全过。
- [x] `beats.py` 不被执行（sentinel 测试）。
- [x] `pytest` 只收集 `tests/`，0 error，全绿（385 passed）。
- [x] `robot_story --sheet` 在合格 fixture 上仍成功。
- [x] 坏输入在 TTS / 渲染前退出，退出码 2。
- [x] 没有新增跳过开关（`--no-svg-diagrams` 是调试用的显示开关，不是校验跳过）。
- [x] 不传 `--svg-diagrams` 时 `Film.svg_diagrams` 为 True；`--no-svg-diagrams` 时为 False。
- [x] 有显式 `diagram_*` 的镜头通过 `SVG001`；没有的给 `SVG002` warn。

**验收结果（2026-11-16）**：除第 1 条外全部满足。第 1 条为 6/7：
`…_app_story_53s_v1` 有 3 个真实 error（4 镜 storyboard 复用了 15 镜的 script / beats / timeline_en），
已记录在回归表，未改用户产出；需要用户决定修复或删除这一期。

## 回归记录（WI-6 执行后填写）

| 期数 | 退出码 | error | warn | 备注 |
|---|---|---|---|---|
| 2026-11-13_ai-direction-robot | 0 | 0 | 7 | 1 条 SCRIPT001（原稿在 /private/tmp，已不存在）+ 5 条 SB007 + 1 条 SVG002 |
| 2026-11-15_每个人都应该打开CLI这扇门 | 0 | 0 | 14 | 13 条 SB007（金句/高亮是改写，不是原话）+ 1 条 SVG002 |
| 2026-11-15_…_app_story_v2 | 0 | 0 | 14 | 同上 |
| 2026-11-15_…_app_story_53s_v1 | 1 | 3 | 3 | **期数本身不一致**：storyboard 只有 4 镜，但 script 指向全稿、beats 和 timeline_en 仍是 15 镜。校验器判断正确；按计划未改用户产出 |
| whiteboard_cli_30s | 0 | 0 | 2 | 1 条 SB007 + 1 条 SVG002；另 1 条 BEATS000 info（无 beats，按故事版处理） |
| whiteboard_cli_30s_v2 | 0 | 0 | 2 | 同上 |
| whiteboard_cli_30s_v3 | 0 | 0 | 2 | 同上 |

**回归结论**：校验器没有误报；英文高亮误判已修复（改为和 `narration_en` 比对）。
`…_app_story_53s_v1` 的 3 个 error 是真实数据不一致，重新渲染会失败；留给用户决定修复或删除，不擅自改 `output/`。

**后续状态（2026-11-16 审计期间）**：`output/` 被外部清理，上表 7 个样本里 5 个文件夹已不存在
（主期数、53 秒试验版、3 个 whiteboard）。上表是清理前的点时间结果；现存
`2026-11-13_ai-direction-robot` 和 `…_app_story_v2` 仍按上表通过。校验器对不存在的文件夹返回 2 是设计行为。

## 执行后记（2026-11-16）

- `cc-suite:audit-fix` 1 轮：18 条 mini-audit 发现全部 fixed（含 4 条 High），全量测试 **385 passed**。
- 本计划没有删除任何旧代码或 `output/` 产出；旧风格只是冻结。
- 审计期间 `output/` 的清理不是本计划所为；回归表已注明。

## 风险与对策

| 风险 | 对策 |
|---|---|
| 误报把正常期数判成 error | 先在 7 个真实期数上回归；不确定的规则先给 warn，不给 error |
| 静态解析读不懂动态 beats | 记 `BEATS009` warn 并跳过深层检查，不阻塞 |
| 校验器依赖 `story` / `robotfilm`，装好的 CLI 可能导入不到 | 在 `check_folder` 内临时加 `sys.path` 桥；导入失败给中文提示；打包问题留给下一轮 |
| 渲染器前置检查挡住一次正常出片 | 先做 CLI 并回归，再接渲染器；误报修规则，不加跳过开关 |
| 改 `pyproject.toml` 出错 | 先备份并用 `shasum -a 256` 核对，一致才改 |
| 旧期数本身有错 | 只报告，不擅自改用户产出；改期数需要用户同意 |

## 回滚

- 代码：回滚本次提交即可；没有数据迁移。
- 配置：从 `pyproject.toml.bak-YYYYMMDD` 恢复，先核对哈希。
- 不删除任何已有产出；校验器只读。

## 旧风格处置（2026-11-16 定）

**结论：冻结，不删除。** “不再用”= 不再新增功能、不再写进文档、不再为新风格做校验；
删除代码需要另一次明确确认。

### 保留（机器人 + SVG 路径必需，不能删）

- `robotfilm/` 全部：`robot_story` 是主渲染器；`compose.py` 是 `Film` 的基类；
  `world.py` 顶部引用 `story.scenery.Scenery`；`svg_diagrams.py` 引用 `vagent.render.icons`。
- `story/narrate.py`、`story/stage.py`、`story/scenery.py`、`story/scenes/`：
  配音时间轴、舞台、路灯/长椅、每镜最短时长都还在这里。
- `story/render.py` 里被机器人版引用的助手（`FPS`、`wrap`、`quote_lines` 等）；模块保留，成片 CLI 冻结。
- `src/vagent` 共享层：`config`、`cache`、`log`、`tts/`、`audio/narration.py`、`audio/mix.py`、
  `subtitles/align.py`、`qa/asr.py`、`script/parse.py`、`render/icons.py`、`render/engine.py` 的 `embed_artwork`。
- `skill/make-video/`。

### 冻结（代码保留，不再投入）

- 经典版：`vagent run` 的 `pipeline.py`、`plan/`、`render/components.py`、`render/canvas.py`、
  `render/motion.py`、`render/theme.py`、`qa/report.py`、`qa/checks.py`、`qa/layout.py`、
  `qa/compliance.py`、`publish/notes.py`、`script/localize.py`、`render/cover.py`、`subtitles/segment.py`。
- 独立小工具：`inbox.py` / `vagent watch`、`publish/youtube.py`、`audition.py`、`demo.py`。
  保留可用，但不再写进默认流程。
- 一笔故事版的成片 CLI：`python -m story.render`（`--stills` 仍被机器人流程使用，不能删）。
- Codex 静帧版成片 CLI：`python -m robotfilm.compose`（类被机器人版继承，不能删）。
- `--world story` 和 `--world robot` 两个旧世界；默认只保留 `--world color`。
- 冻结的含义：不删代码、不删测试、不再扩展；发现 bug 仍可修。

### 直接移除（文档层面）

- `SKILL.md` 的 2W 白板一节：代码里没有 `--style whiteboard`，是死文档。
- README / SKILL 里把旧风格说成“并列可选”的表述；改成“仅明确要求时”。

### 以后删除（需要用户再次确认）

连续 2 周以上没有使用，并且 `grep` 确认机器人路径不再引用时，再考虑删除：

- 经典版整套（上面“冻结”里的 `vagent run` 相关模块）；
- `story/hero.py`、`story/forest.py` 和一笔专用的 scene 模块（前提：确认一笔不再用）；
- `robotfilm/compose.py` 的 CLI 入口（类保留）。

删除前必须：列引用图、跑全量测试、确认不删任何 `output/` 产出。

## 不在这份计划里（下一轮）

- `episode.json` 清单 + LLM usage / 费用记录（Codex 的建议）。
- 统一旁白 / 字幕 / QA 策略（原第 2 条）。
- 镜头检查点 + 镜头级缓存（原第 3 条）。
- 把 `story/`、`robotfilm/` 纳入打包（原第 1 条的后续）。
- 把 `diagram_zh/en` 从“有就校验”升级为“每镜必填”（先让 `SVG002` warn 跑一段时间）。
- 清理 `auto_plan()` 的关键词回退（等显式图解覆盖到 100% 之后）。
- 除 WI-9 把 SVG 默认打开外，本计划不改变任何视频画面；WI-9 的效果就是让最终形态生效。
