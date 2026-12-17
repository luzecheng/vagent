# 动画 V2 表演、物理和喜剧编排

项目级参数保存在工程的 `config/` 下。首次初始化从 `examples/animation/curly-v2/` 复制，之后只补齐缺失文件。动作使用 0 起始帧，区间左闭右开。相同时间对应 Blender 帧号加一。30 fps、48 kHz 下每帧 1,600 个采样。所有角度用弧度，长度用米，名称带 `_mm` 的值用毫米。镜头焦距为毫米。

## 角色与动作

`performance.json` 的 `presets` 存放表演，`order` 决定演示顺序。修改 `pose` 中的目标、`gestures` 中的一次性动作及可选 `delays` 即可制作变体。先用 `animation v2 工程 --phase emotions --preview` 检查各情绪峰值。完整演示中每种表演默认 30 帧。表演层用 `performance.sample` 按绝对帧采样，`blend` 逐部位混合，`acting.apply` 在当帧基础姿势和手臂 IK 之后叠加。可仅选 `parts`，例如只改眼眉，保留持物手。

| 组 | 主要通道及范围 | 使用 |
|---|---|---|
| eyes | lid_l、lid_r −0.25…1，lower_l/r −0.2…1，pupil 0.5…1.35，yaw ±0.7，pitch ±0.65，cross、blink 0…1 | 独立眼皮、眯眼、斜视、斗鸡眼。look 给世界坐标目标，gaze 在两个目标间缓动 |
| brows | raise_l/r −0.024…0.055，tilt_l/r ±0.72 | 左右独立挑眉、压眉、蹙眉。眉跳用 brow_pop |
| mouth | smile −1…1，open、clench、tongue 0…1 | 负值撇嘴，正值微笑。松鼠使用上下颚、嘴角形态键、牙齿；小鸭使用上下喙 |
| head | nod ±0.5，tilt ±0.65，turn ±1.6，ear_pin 0…1 | 点头、歪头、回望、压耳 |
| body | lean ±0.4，side ±0.38，bob ±0.045，squash 0.78…1.21，neck −0.040…0.024，chest ±0.10，shift ±0.045 | 前后倾、侧倾、起伏、伸缩、缩脖、挺胸和横向重心 |
| tail | sway ±0.7，droop ±0.8，puff 0.75…1.25 | 松鼠尾巴摆动、垂下、蓬起。鸭的 sway 和 droop 驱动卷毛 |

| 情绪 | 主要读点 | 情绪 | 主要读点 | 情绪 | 主要读点 |
|---|---|---|---|---|---|
| neutral 平静 | 自然眨眼 | happy 开心 | 抬颊微笑 | proud 得意 | 挺胸抬头 |
| confused 疑惑 | 错眉歪头 | suspicious 怀疑 | 眯眼斜视 | surprised 惊讶 | 眉跳张嘴 |
| shocked 震惊 | 后仰放大反应 | angry 生气 | 压眉咬牙 | frustrated 沮丧 | 垂头撇嘴 |
| embarrassed 尴尬 | 回避视线 | sad 难过 | 垂耳收身 | guilty 自责 | 低头缩颈 |
| curious 好奇 | 前探 | determined 下定决心 | 凝视 | relieved 如释重负 | 放松回稳 |

`intensity` 为 0–1 混合权重。持续 `duration` 含入场 `transition` 与出场 `release`，均为整数帧。部位延迟推移整个包络。微动由 `micro` 管理，呼吸按米和 Hz，眨眼周期和半宽按秒，尾摆及晃动按弧度。表演特写可设 `micro=False` 并定点眨眼。可用动作类型为 nod、shake、tilt、turn、brow_pop、blink，字段 at、frames、amount 分别是组内起点、持续帧数、幅度。可从主机 Python 运行下例观察通道。

```python
from pathlib import Path
from vagent.animation.v2.experiments import preset
from vagent.animation.v2.performance import sample

lib = preset(Path("output/Animation-Studio/Curly-V2"), "performance.json")
state = sample(lib, "curious", 18, start=10, duration=30, transition=6, release=8,
               intensity=.76, delays={"eyes": 0, "head": 3, "body": 6},
               gestures=[{"type": "tilt", "at": 1, "frames": 14, "amount": .18}])
print(state["weights"])
```

## 物理与约束

`physics.json` 的解析弹簧按绝对时间求值，可随机定位和断点续算。以 `Physics.response(t)` 表示单位阶跃，以 `impulse(t)` 表示速度冲击。两者接受秒。伸缩作用于局部姿势，`scale` 对横向作体积补偿。不同镜头只使用所需的求解函数。

| 参数 | 默认 | 物理含义 |
|---|---|---|
| stiffness | 535 | 刚度 N/m，固有角频率为 √(k/m) |
| damping | 0.205 | 阻尼比，1 为临界阻尼，大于 1 时不过冲 |
| mass | 1 | 有效质量 kg。增加会放慢响应 |
| elasticity | 0.95 | 0–1 振荡分量混合权重 |
| overshoot | 0.34 | 正向超调的平滑上限，按单位阶跃比例 |
| follow_delay_frames | 4 | 次级跟随延迟。动作轨可独立指定耳朵、尾巴等的时差 |
| squash_factor / stretch_factor | 0.20 / 1.14 | 最大压缩比例和拉伸倍率 |
| anticipation | 0.13 | 反向预备幅度比例，使用 anticipate 函数 |
| gravity | 9.81 | 抛物线重力加速度 m/s² |

手臂用 `arc` 走弧线，`balance` 按作用力、作用高度和支撑半径限制重心转移，`follow` 用驱动曲线的增量和弹簧阶跃响应求跟随。脚步由 `support.plant` 逐脚独立指定 from、to 两个根位姿 [x,y,z,yaw]，以及 L、R 两对起落帧和 height 抬脚高度。支撑时锁定世界坐标，摆动期走正弦抬脚曲线。角色离地要声明 airborne 或独立脚的 swing，不能把滑动当作离地消除。

红梳用冻结版本的 13 齿尖几何，在当帧卷毛形变网格的最大连通壳上投射采样，反推手腕。装饰绒丝不会提前顶住红梳。目标保证头皮分离面额外 0.5 mm，`rebound.yaml` 中 `brush.compression_mm` 允许 0.1–1.5，`sweep_mm` 允许 0–55。验收独立计算齿与头、齿与羽毛主体的三角面交叠。沿齿轴九点取最近距离便于同 V1 比较，不代表压力。柔软物的少量嵌入是接触检测的一部分。短绒跟随载体，暂未逐根模拟碰撞。

## 节奏和声音

`rebound.yaml` 是可执行样例。`timing.compile_sequence` 支持 setup、anticipation、action、hold、surprise、reaction、double_take、payoff。每拍选择 frames 或 duration 秒之一，按累计边界四舍五入。speed 大于 1 时加快。repeat 按 escalation 递增加力，到 1 封顶。variants 按 beat id 局部覆盖。场景适配器负责将 action 映射到手、脸、头、道具与相机。新增动作名需有相应绑定，不能直接执行 YAML 携带的代码。

```yaml
comedy_sequence:
  id: reaction_test
  beats:
    - {id: glance, type: setup, duration: 0.6, action: inspect, camera: pair}
    - {id: pause, type: hold, frames: 18}
    - id: snap
      type: surprise
      frames: 32
      action: feather_spring_back
      camera: impact
      reactions:
        - {character: squirrel, emotion: shocked, delay_frames: 2, transition: 3, duration_frames: 15, release: 6, delays: {brows: 2, tail: 10}}
      sounds: [curl_pop, {sound: brow, reaction: squirrel, part: brows}]
  variants:
    faster:
      beats: {pause: {frames: 6}}
```

这段独立示例用于编译测试。第一集实际替换使用完整 270 帧配置。camera_lead_frames 提前切镜，音效 offset 为非负帧数，reaction 与 part 把声音锁到一个表演部位。gain 是线性幅度，pan 为 −1 至 1。动作与混音共享帧号，独立复核编码后音轨相对 WAV 的偏移。每个输出的 build 子目录保留 sound.json 和 mix.wav。

同一笑点宜先试短、中、长三版。正片示例停顿 20 帧，回弹起点为段内第 154 帧。修改分拍总长时，注意调整反应尾段和镜头落点。原故事第 7–16 秒的替换窗口固定，超长或过短将被拒绝。延迟来自这一条动作指令，其他角色和镜头可以独立设置。
