# VAgent 机器人公共动作库

## 语义驱动讲解

湖边 3D 机器人 `cycles_lakeside` 默认开启自动讲解。正常提供文稿和配音即可。开场结束后，系统按中英文的字幕分句、上下文、分镜情绪和配音选手势，结合逐字时间、声音强弱、音高变化与停顿调整动作。没有逐字时间时按词在句中的位置估计，没有配音时也可以预览文稿对应的动作。

![湖边机器人在十种讲解情境中的手势和站姿](robot-presenter.jpg)

| 讲解内容 | 画面中的动作 |
|---|---|
| “过去是人努力适应机器，现在是机器开始适应人” | 先向观众左侧示意，再转向右侧 |
| “你有没有想过……” | 侧头思考，给观众留出思考时间 |
| “第一点、第二点、第三点” | 依次用手势列举 |
| “终于取得了突破” | 如果语气和时长合适，在“突破”的重音处轻跳 |
| “没能取得突破” | 收小动作，采用思考姿势 |

自动讲解只从公共舞步中取短片段，包括舒展摆臂、横向滑步、踏步、轻跳和重心律动。两次点缀至少相隔 3.6 秒，同一动作至少间隔 9 秒。语速过快、音量偏低或情绪凝重时不加舞步。完整八拍、整圈转身等动作由创作者明确指定。系统在本地用规则判断，反讽、隐喻和跨段对照可能需要手动调整。

已有时间轴的项目可以直接预览。把示例路径换成项目目录，命令不会启动 Blender。

```bash
.venv/bin/vagent motion preview output/项目目录 --lang zh
.venv/bin/vagent motion preview output/项目目录 --lang en --json
```

每行显示动作高点的秒数、手势、选用的舞步和台词。渲染阶段会把实际使用的安排写入 `robot2/motion_plan_zh.json` 或 `robot2/motion_plan_en.json`，包含讲解意图、关键词、时间依据和动作幅度。预览读取静态配置，动态生成的编排以渲染记录为准。

在 `robot2/beats.py` 的现有 `BEATS` 中，可以只覆盖需要调整的镜头。

```python
BEATS = {
    3: {"gesture": "think_ponder"},     # 指定思考手势，保留语音节奏
    4: {"auto_motion": False, "pose": "stand"},  # 安静站立
    5: {"gesture": "open_world_palms"}, # 双掌展开
}
```

脚手架生成的 `stand`、`explain`、`wave`、`heart`、`shrug` 是基础提示。手动 `gesture`、`pulse_*` 舞步和 `actions` 编排优先，所在镜头不再自动添加舞步。若要整集恢复原有手势逻辑，把 `CYCLES_LAKESIDE` 字典里的 `"auto_motion"` 改为 `False`。Three.js 使用独立的动作系统。

## 电光踏拍

每个动作占 8 拍。可按名字单独调用，也可以连续编排。原编舞由 16 个动作组合成 42 个八拍，合计 336 拍。动作代码随 `vagent.motions` 提供，新项目无需保留原 MV、音源、灯光或帧缓存。

![电光踏拍的 16 个动作在湖边场景里的实渲画面](robot-motions.jpg)

## 选择动作

在 VAgent 根目录运行以下命令。第一条列出中文名称，第二条组合四个舞步，第三条生成原始顺序。后两条输出可直接放入 `BEATS` 的单镜头配置，不会启动渲染。

```bash
.venv/bin/vagent motion list
.venv/bin/vagent motion plan pulse_glide pulse_spring pulse_spin pulse_finish --bpm 120
.venv/bin/vagent motion plan --original --bpm 101
```

| 调用名 | 动作 | 调用名 | 动作 |
|---|---|---|---|
| `pulse_wake` | 亮眼起舞 | `pulse_hook` | 副歌主舞步 |
| `pulse_groove` | 重心律动 | `pulse_switch` | 交替换步 |
| `pulse_glide` | 横向滑步 | `pulse_wave` | 手臂波浪 |
| `pulse_tut` | 手臂几何舞 | `pulse_spin` | 整圈转身 |
| `pulse_bounce` | 弹跳换脚 | `pulse_break` | 机械停顿 |
| `pulse_sway` | 左右摇摆 | `pulse_slide` | 后仰滑步 |
| `pulse_breeze` | 舒展摆臂 | `pulse_shuffle` | 快速踏步 |
| `pulse_spring` | 蓄力起跳 | `pulse_finish` | 收势定格 |

## 在讲解视频里穿插舞蹈

在项目的 `robot2/beats.py` 中选择开场之后的镜头。下面的第 3 镜用一个动作填满镜头，第 4 镜按每分钟 120 拍连续跳 8 秒。按实际分镜替换编号和时长。

```python
ACTOR = "cycles_lakeside"
BEATS = {
    3: {"walk": 0, "pose": "pulse_groove"},
    4: {
        "walk": 0,
        "actions": [
            {"pose": "pulse_glide", "duration": 4.0},
            {"pose": "pulse_spin", "duration": 4.0},
        ],
    },
}
```

- `duration` 以秒计，每个八拍的时长等于 `480 / BPM`。动作从镜头开头依次计时，超过镜头结尾的部分会裁掉。可按需要把长编舞分给多个连续镜头。
- 湖边场景保留原开场，默认前 4.5 秒。连续舞步共用手脚衔接，舞段首尾与讲解姿势过渡。说话时优先保留口型。普通讲解无需配置舞步。
- `robotfilm.poses.resolve` 提供同名侧视姿态。完整转身、立体关节和面屏表情使用 Blender Cycles 路径。Three.js 有独立的动作系统。
- 改变动作或顺序后，受影响的 Cycles 舞台要重新渲染。相同配置可复用现有舞台缓存。

## 在自定义 Blender 舞台里使用

普通 Python 可以用 `Dance.sample(seconds)` 取得目标位置和姿态。Blender 自带 Python 需要能导入本项目的 `src` 目录。传入 VAgent 陶瓷白机器人的 `rig` 和 `mats`，即可在自定义场景中调用。第一拍的时间由使用方决定，示例沿用原舞台 0.30 秒的起拍点。

```python
from vagent.motions import Dance
from vagent.motions.blender import apply

dance = Dance(("pulse_wake", "pulse_glide", "pulse_spin", "pulse_finish"), bpm=120)
# 在每帧的场景更新中调用，frame 从 0 开始
state = apply(rig, dance.sample(frame / fps - 0.30), mats=mats)
```

`Dance()` 还原《电光踏拍》整套编舞，默认 101 BPM。可用 `dance.at_beat(beat)` 直接按拍采样。返回的身体目标不含外部音乐或场景。`apply` 保留角色在场景里的根节点位置与朝向，返回角色局部空间的头部、双手和双脚位置，供镜头跟随或手部光轨使用。

