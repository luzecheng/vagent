# 把这一集的修正带到下一集

《一张空照片》的追逐试镜留下了三条可复用的做法。以后拍挥球拍、抡锤子、上梯或挂住道具，可以直接从已调好的动作开始。每个镜头仍由导演决定动作幅度、停顿和机位。

| 拍什么 | 动手前先做 | 逐帧检查 | 复用入口 |
| --- | --- | --- | --- |
| 握住长柄挥动 | 用握点和方向同时带动杆端与道具头 | 接头有无间隙，杆长和安装角有无变化。弹性变形另指定时段 | [SocketProp](../src/vagent/animation/cinema_v31/interaction.py) |
| 走近梯子再往上爬 | 在梯子前侧摆好双脚，再交替落脚。梯级模型与鞋底目标共用坐标 | 登梯前的有符号净距及每次落脚偏差 | [Climb](../src/vagent/animation/cinema_v31/interaction.py) |
| 承重、悬挂 | 入画时就放好支撑物，利用原有边缘承重 | 接触面间距、相对支点的滑移、接触前后增减的零件 | [part_delta](../src/vagent/qa/motion.py) |
| 碰撞后反弹 | 从真实碰撞点起飞，按接触面法线算速度 | 转向早了几帧，起飞点偏移多少 | [第 3 集反弹动作](../src/vagent/animation/cinema_v31/motion.py) |
| 坐上移动的椅子 | 让身体跟随座面，再做小腿动作 | 失去支撑的距离和穿入椅面的深度 | [第 4 集滑椅检查](../src/vagent/animation/cinema_ep4/seat_check.py) |

## 开拍前

涉及拿取、交接或抛出道具时，按[角色与道具交互预检](critic-v2/prop-preflight.md)编排握点、方向和时段。在分镜阶段运行 `vagent animation interactions "$project" --plan-only`，场景烘焙后去掉 `--plan-only` 回读实际接触。

```sh
.venv/bin/vagent animation checks
.venv/bin/vagent animation checks "$project" --board "$project/animation.json"
```

第一条列出已有做法。第二条查指定分镜。命令不执行项目里的脚本，也不调用在线服务。省略分镜路径时先读 `rendered.json`，再找 `animation.json` 或 `storyboard.json`。只传 `--board` 时生成制作清单。指定其他版本时，把对应的分镜和 `--video` 一起传入，结果单独写入 `build/motion_inspection.md`。

通用动画建项、预览、渲染和 Cinema 制作会按当前分镜给出 `build/motion_brief.md`。动物冒险建项时先写入 `continuity.json` 的 `motion_brief`，制作阶段再生成清单。知识视频沿用只读的 `episode check`，在原报告用 MOTION001 提示适用的经验。中文、英文动作词或道具名只能定位候选镜头。没匹配到时仍可手动登记。

## 制作动作

以下是换了一组尺寸和角度的道具。坐标按画面向右、向下、向镜头为正，角度用弧度，长度用同一套单位。

```python
from vagent.animation.cinema_v31.interaction import SocketProp, Climb

racket = SocketProp(length=160, angle=0.1, radius=70, depth=20)
end, centre, tilt = racket.from_grip((230, 310, 60), -0.7)
shaft, left, right = racket.shaft_path(end, tilt)

stairs = Climb(origin=(206, -50), yaw=.74, rungs=5,
               start=((-180, 605, 284), (-116, 605, 300)),
               rise=92, run=44, rung=(33.5, 65), top=(31, 27),
               half_width=29, lift=18)
soles = [stairs.striding(side, 1.5) for side in (-1, 1)]
```

让模型使用这些位置。挂住后改由已知接触点反算道具中心，用 `racket.socket(centre, tilt)` 找回同一接头，受力阶段用 `flex` 控制等长弯曲。登梯从第 0 拍跑到 `stairs.beats`，每个整数拍对应一次落脚。给声音和动作使用同一个时钟。

## 验收一个具体剪辑

1. 在工程根目录放 [motion_plan.json 示例](../examples/animation/interaction/motion_plan.json)，按实际影片改镜头 ID、帧率、帧数、检查区间和容差。示例对应[追逐试镜分镜](../examples/animation/interaction/animation.json)。第 0 帧起算，区间包含首帧，排除末帧。每条检查要覆盖对应经验的全部指标。
2. 在渲染器中从求值后的物体读回数据。测接触用两个独立物体的世界坐标。不要直接把期望值当作测量。对固定零件做集合比较，单独排除有意出现的特效。每条通道按全片帧号存放，区间外可以填 `None`。距离误差和角度偏差取绝对值。只有前侧净距 `front_clearance` 使用下限，其他指标使用上限。
3. 由制作脚本在对应影片编码后调用下方函数。[第 5 集采集脚本](../examples/animation/interaction/capture.py) 展示了 Blender 回读，需要放在对应的试镜工程中运行。调用者负责保证场景确实来自这个剪辑。程序校验分镜、检查计划和 MP4 的摘要，并读取成片的帧数与帧率。单独一份 MP4 无法恢复三维接触关系。

```python
from vagent.qa.motion import record

# signals[检查 ID][指标名][从零开始的帧号] = 实测数值
record(project, board, plan, movie, signals, frames=frame_count, fps=frame_rate)
```

4. 运行 `.venv/bin/vagent animation checks "$project" --strict`。查看 `build/motion_review.md` 和同名 JSON。单帧超限会报首个异常帧及异常帧数。换了影片、计划、分镜或缺帧均须复测。严格模式要求有实测且全部通过。文字命中但没有逐帧数据的项目会标为待复核，正常制作可以继续。
5. 已接入候选片检查的渲染器遇到已声明但没通过的检查时，会将新剪辑另存为 `build/motion_candidate.mp4`，原正片保持不变。可对候选片和对应分镜读回并用 `--video`、`--board` 复查。自有渲染器在替换旧成片前调用 `write_checks(root, board, movie=temp, candidate=final.name)`。预览、试镜、正片分别保存记录。复看最终画面和音效后再认定交付。

## 下次发现问题时

先记下可复现的坏帧与修好后的画面。提取动作或测量方法，把镜头时间和场景尺寸留给单集。在 [config/production_lessons](../config/production_lessons/) 新增一个以唯一标识命名的 JSON，参考 [seated.json](../config/production_lessons/seated.json)。填写来源、关键词、预防步骤、复用入口和误差指标。重新运行检查即可读取新经验，无须改各条制作流程。新指标需要相应的实测通道。

把坏帧、正确动作、缺数据、错版本加入[回归测试](../tests/test_production_lessons.py)。确认同一套代码换一件道具或另一组尺寸也能用。没有通过复测的尝试继续保留在单集工程中。

```sh
.venv/bin/python -m pytest -q tests/test_cinema_interaction.py tests/test_production_lessons.py
```

