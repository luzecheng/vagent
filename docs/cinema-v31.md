# Vagent Cinema 3.1 动作喜剧制作

## 第三集《慢一点，快门！》

无对白，60 秒，44 镜，1280×720，24 fps，48 kHz 立体声。与第二集使用同一横屏系列规格。第 18 至 41 秒包含 552 帧冲刺、跳跃、滑行、弹射、撞布、穿板和摔倒镜头。

打开已制作的工程时，先看 `studio.html`。可逐帧前后走、循环单镜、四分之一速看碰撞。相机图标下方的编辑器能导出新的镜头说明和调色配置。所有制作均在本机运行。正式图像使用 Blender Cycles CPU、AgX、两采样和 OpenImageDenoise。无外部模型调用。

## 新建第三集的另一个版本

在 Vagent 仓库根目录运行，路径应为未使用的工程名。Blender 5.3、FFmpeg 和项目 Python 环境须可用。初次搭景需要 `output/Animation-Studio/Curly-V2/library` 中的版本化模型库。第二集的剧照会嵌入墙上相框。缺照片时使用剪影。母带已随交付工程保存，单独重制音轨时，本机乐器可用则读取本地乐器音色，缺失时使用合成音色。

```bash
p=output/Animation-Studio/Curly-Cinema-E03-Test
.venv/bin/python -m vagent.animation.cinema_ep3.story "$p"
.venv/bin/vagent animation cinema "$p" --phase bake
.venv/bin/vagent animation cinema "$p" --phase preview
.venv/bin/vagent animation cinema "$p" --phase render
.venv/bin/python -m vagent.animation.cinema_ep3.excerpt "$p"
.venv/bin/vagent animation cinema "$p" --phase verify
.venv/bin/vagent animation cinema "$p" --phase pack
.venv/bin/vagent animation library
```

- `bake` 写入 Quickstep.blend，在新进程重新读取关键帧。发现脚、手或尾巴基础网格低于地板超过 3 毫米时，查看 build/floor_warnings.json。
- `preview` 渲染 384×216、每秒 8 张独立画面，以 24 fps 的时间轴复核配乐与节奏。正式片逐帧计算 24 fps。
- `render` 可中断重跑。逐帧核对 SHA-256，已完成的合格画面跳过，缺失或损坏的画面重算。多个工程可放在同一条 cinema 命令中，依次渲染。
- 只改 `grade`、片名或镜头文案时，备份 animation.json 和现有成片，运行 `--phase compose`，再核验和归档。输出会更新。解压归档后需先执行 render 生成未随包分发的帧缓存。
- 独立导出动作样片的脚本可指定 `--first 432 --stop 984`，帧号从零起，结束帧不包含在内。重新调色后要重新导出样片。
- 更改动作、资产或灯光时请用新工程重做 bake。第三集的动作和机位已按 44 个切点排练，改切点需同步更新 story、action、acting、lens、music 和检查点。

## 可调参数

首次 bake 前在 animation.json 的 action 中修改。距离用米，时间用秒，角度用弧度。

| 参数 | 第三集值 | 作用 |
| --- | --- | --- |
| stride.step | 0.236 | 一步前进距离，通用 Stride 也支持负步长倒退 |
| stride.period | 1/6 | 单步时长，第三集和 9 个落脚音锁定 |
| stride.stance | 0.64 | 同一只脚支撑的时长，以单步周期计 |
| stride.lift | 0.104 | 离地高度 |
| stride.lag | 0.09 | 步态引起的次级摆动延后量 |
| follow | 0.12 | 撞击后耳朵、尾巴、头毛和领结的延迟响应 |
| bounce.restitution | 0.93 | 反光布法线方向反弹速度比 |
| bounce.friction | 0.04 | 反光布切向速度损失比例 |
| bounce.gravity | 3.2 | 慢动作段的有效重力加速度，单位 m/s² |
| scatter | 34 | 单次纸屑和飞絮数量 |
| shake | 1 | 镜头震动倍率，设零关闭 |
| grade.tracking | 1 | 可选的画面边缘横向拖影倍率，设零关闭 |

## 在新故事中使用动作

`cinema_v31/motion.py` 可单独测试，不需要启动 Blender。先确定地面接触、起跳、撞击和落点，再设置表情与跟随。支撑脚在世界坐标中锁住，跨步阶段沿平滑曲线换位。取景时预留尾巴和飞行轨迹，不要只让视线跟住头部。

```python
from vagent.animation.cinema_v31.motion import Stride, arc, reflect, flight, ring
run = Stride(step=.22, period=.18, lift=.09)
pose = run.pose(.36, origin=-1.2)
airborne = arc(.5, 0, 1, (-1, 0, 0), (1, 0, .3), rise=.65)
outgoing = reflect((-2, 0, 1), (1, 0, 0), restitution=.92)
after_hit = flight(.25, 0, (.3, 0, .6), outgoing, gravity=4)
ear = .22 * ring(.31, .12, hz=2.3, decay=5)
```

| 位置 | 职责 |
| --- | --- |
| cinema_v31/rig.py | V2 双足角色脚底定位、手臂分段、翅膀抓握、卷尾锚点、头毛与领结次级运动 |
| cinema_v31/scatter.py、optics.py | 抛飞、飘落、平移镜头边缘拖影 |
| cinema_v31/cues.py | 复用 V2 喜剧节奏编译器，把镜头、阶段和音效定位到帧与采样点 |
| cinema_v31/record.py、support.py、signature.py | 关键帧、摄影机、表情烘焙，基础网格触地检查，修订前后逐帧变换对比 |
| cinema_ep3/mo.py、salon.py、props.py | 树懒角色、照相馆、香蕉皮、地毯、横杆、反光布、海滩照相板 |
| cinema_ep3/story.py、action.py、acting.py、lens.py、unit.py | 本集分镜、动作编排、表演、机位和 Blender 搭景入口 |
| cinema_ep3/music.py、rhythm.py、finish.py | 音乐、拟音、喜剧节拍、调色与三次相纸定格 |
| cinema_ep3/workflow.py、publish.py、checks.py、readback.py、excerpt.py | 工程保护、断点恢复、合成、审片、短片输出和归档 |

## 验收边界

地板检查覆盖接近地面的角色基础网格，排除毛发曲线、变形后的形态键表面和布景。脚位测试采样连续支撑帧，爪尖和胳膊的绑定点误差不能证明毛绒表面完全无穿插。挂杆、倒板、尾巴压扁和扑撞采用设计好的接触时刻、几何约束和卡通动力学。毛发依附身体、耳朵、毛束和尾巴运动。每根毛发没有独立动力学求解。高亮闪光和照片边框由后期完成。检测到的快速画面变化需对照剪辑和动作复看，不能仅凭跳变阈值断定掉帧。

`Quickstep.blend` 可单独检查角色、布景、灯光、形态键和摄影机。完整剪辑、画框、闪光、调色、边缘拖影和立体声在 Vagent 中合成。归档含此次使用的场景、部分源代码与音轨，重制需要原 Vagent 环境及依赖。

## 跨集调用慢慢

第三集工程的 `library/Mo` 包含独立的中性姿势模型 Mo.blend 和 character.json。标识为 character.sloth，版本 1.0.0。新工程使用这套模型时，把这两个文件一起放在对应的 library/Mo 子目录，再执行 bake。程序会核对摘要、节点、版本与毛发数量。缺少目录时可以从 mo.py 重新生成，目录存在但摘要不符会中止。Blender 也能单独追加 character.sloth 集合。

在 Blender 的 Vagent 场景中，载入标准库后可以直接控制慢慢。reach 取 0.5 表示向前伸手，取 1 配合 lean=0.85 表示拾物。spread 控制展臂，smile 与 blink 取 0 至 1。角色脚底位于根节点。抓握点为 rig["hand"]。

```python
from cinema_ep3 import mo_asset, mo
rig = mo_asset.append(ctx, project / "library/Mo")
mo.pose(rig, (0, 0, 0), reach=1, lean=.85, smile=.3, t=.5)
```

可用以下命令在全新 Blender 进程中检查模型。导出到新目录时把 check 换成 export。

```bash
blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  -P src/vagent/animation/cinema_ep3/mo_asset.py -- check "$p/library/Mo"
```
