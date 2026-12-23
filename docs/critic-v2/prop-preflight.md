# 角色与道具交互预检

在正式渲染前核对动作设计、已烘焙的场景和网格接触。命令只运行仓库内的 Blender 回读脚本，禁用场景自动执行，不需要 MP4、云模型或联网。

## 制作顺序

1. **写分镜。** 把谁拿什么、哪只手、哪个部位朝哪边、何时脱手或交接写清楚。`animation checks` 的经验库按动作词提示候选镜头。创建和准备工程时，`build/interaction_brief.json` 列出候选、已声明的阶段、还没有规则的镜头。文本命中无法证明发生了接触。
2. **写交互计划。** 将[第三集配置](../../src/vagent/animation/cinema_ep3/interaction_plan.json)作为格式参考，在新工程根目录编写 `interaction_plan.json`。使用本集的资产绑定、物体名称、镜头 ID 和容差。不要照搬第三集的帧号或方向。计划与原有 `motion_plan.json` 并行，后者继续负责成片检查。
3. **验证计划。** `--plan-only` 不启动 Blender。它检查镜头边界、手部归属、重叠占用、事件顺序和时间轴。`planned` 表示配置有效。未编排的候选镜头需要制作人员判断是否需要补规则。
4. **回读场景。** 准备好烘焙文件后运行预检。读取计划窗口的每一帧，输出有向轴、手部和道具锚点位置、渲染开关、相机投影以及要求的网格相交结果。重新运行会重新测量。
5. **正式制作。** Cinema 的第二、三、四集和 AfterRain 生产入口在正式出帧和重新合成前执行已声明的检查。第三、四集单独 bake 时也检查。出现异常或缺测会阻断，低清预览保留审片用途。旧的 verify 仍可检查原始成片。自有渲染脚本需要在输出帧之前显式调用 `gate`。没有计划的其他旧工程只收到分镜提示，不会凭关键词自动判错。

```sh
project=output/Animation-Studio/Curly-Cinema-E03
.venv/bin/vagent animation interactions "$project" --plan-only --out output/QA/ep03
.venv/bin/vagent animation interactions "$project" --out output/QA/ep03
```

默认将结果写入项目的 `build/`。对历史工程使用 `--out` 可以在项目外复核。交互不通过时返回 1。`interaction_preflight.md` 供审片，`interaction_preflight.json` 记录期望、实测、首个异常帧、连续区间、修复建议和摘要，`interaction_samples.json` 是原始逐帧数据。验收时 Critic V2 对存在绑定证据的 Cinema 分集重新核对场景、计划、分镜、采集脚本和测量摘要，并从测量重算结论。归档时一同保存计划及证据。

## 交互约定

- 从 `0` 帧起计，`start` 包含当前帧，`stop` 排除当前帧。Blender 读取第 `n+1` 帧。项目镜头给出秒数，`fps` 负责换算。一个实体道具使用一条连续轨迹，允许只覆盖需要验证的连续片段。
- `marks` 绑定物体、局部点 `point`、局部有向轴 `axis` 和可选的见证网格 `mesh`。按角色与左右手命名，包含所有可能误拿的候选手。同一个物体不能同时充当自己的手和道具。`direction` 为世界方向，`angle_deg` 是允许夹角。第三集取角色自身右翅，柄轴朝下，25 毫米、30° 是此测试的工程容差。
- 距离按 Blender 世界单位。`grip_tolerance` 控制最大握点间距，`max_step` 控制连续帧间物体原点的位移。相同状态在切镜时可重新摆位，抛接和落地的边界仍检查连续性。
- `held` 指定一只手。`handoff` 同时检查交出和接收两只手，顺序必须与相邻两个握持阶段一致。`touch` 适合瞬时接触按钮。`flight` 需要脱手和最小移动量 `min_travel`，可不限制朝向。`rest` 要求静止支撑面的 `floor_z`、`floor_tolerance` 和 `max_drift`。此时原点必须设在支撑位置。
- `require_intersection` 用两个独立网格求值后的三角形检查表面相交，适合需要轻微嵌入的毛绒握持。刚好相切、被完全包含、毛发和软组织不能仅靠此项判断。`in_frame` 只检查指定点是否落在机位内，无法证明没有被遮挡。缺数据保留 `unknown`，置信度未校准时保持为空。

自定义 Blender 工作流可在保存场景后用项目 Python 运行下列代码。场景名必须是生产实际使用的文件。新项目如需强制计划存在，可在调用 gate 之前先调用 `inspect(..., explicit=True, plan_only=True)` 并要求结果为 `planned`。

```python
from pathlib import Path
from vagent.qa.v2.project import read
from vagent.qa.v2.prop_preflight import gate

root = Path("output/Animation-Studio/MyEpisode").resolve()
gate(root, read(root / "animation.json"), "MyScene.blend")
```

## 第三集实证

原始镜头与修正对照分别回读 198 帧，覆盖 F0–194 和 F377–379。F156–161 属于 6.500–6.750 秒。第 156 帧，原场景的柄部握点距左右翅尖分别约 246.9 与 265.2 毫米，柄轴与倒持方向相差 180°。握持窗口 162 帧中右翅与柄部网格相交 0 帧。修正对照中 162 帧均相交，握点误差小于 0.001 毫米。F162 进入飞行，F180 落地。按快门 F377–379 在原场景也通过。树懒特写中的检查只涉及舞台连续性，不能把画外异常计为观众能看到的画面错误。

三个额外受控 Blender 副本分别把皮放到左翅、只反转方向、只偏移握点 60 毫米。每份均只触发预期类型，均定位到 F156–161。原工程隔离副本从正式渲染入口提前中止，测试监视器记录渲染与发布调用均为零。没有重渲、替换或修改第三集。完整工程仍有五个文字候选镜头未编排，`idea`、`mark`、`vault`、`reach`、`button`。这些结果只适用于已编排的动作，不能推断全片或未来剧集自动通过。

本机记录在 `output/Critic-V2/prop-preflight/`。`gate-final/proof.json` 为拦截证据，`critic-final/report.json` 为成片复验，`control`、`wrong-hand`、`upright`、`detached` 为相互隔离的测试工程。下方脚本只新建测试工程，默认制作正确对照。生成故障时追加 `--fault wrong-hand`、`--fault upright` 或 `--fault detached`，每次选择新目录。

```sh
src=output/Animation-Studio/Curly-Cinema-E03
dest=output/QA/prop-control-new
blender -b --factory-startup --disable-autoexec "$src/Quickstep.blend" \
  --python-exit-code 3 -P tools/critic_prop_control.py -- --out "$dest"
cp "$src/animation.json" "$dest/"
cp src/vagent/animation/cinema_ep3/interaction_plan.json "$dest/"
.venv/bin/vagent animation interactions "$dest"
PYTHONPATH=src:. .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_prop_preflight.py
```

测试工程不具备正式剧集的完整发布记录。新拍摄版本必须重新烘焙并通过原有场景、动作、音画与发布检查，不能只修改旧清单的摘要。
