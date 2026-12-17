# 卷卷照相馆 · Vagent Animation Studio V2 生产手册

本工程是离线、无对白的 Blender 动画流水线。导演在分镜、动作和节奏配置中作选择。系统负责装载、编排、姿势求解、逐帧渲染、混音、检查和交付。全程可在本机运行，无需第三方生成服务。

## 先看交付

打开 `output/Animation-Studio/Curly-V2/animation_v2_review.html`。在「9 秒对照」中选择动作、反应、机位或声音标记，暂停后逐帧前进或后退。普通播放时两路视频由浏览器分别解码，慢设备上可能有短暂时差。严格逐帧对照用「合成对比」，左右画面共用一个时间戳，音轨取 V2。可离线导出、导入审片备注。改过的备注保存在导出的文件中。HTML 与同目录视频一起移动。

主片使用 `animation_v2_optimized_60s.mp4`。可编辑版本为 `Curly-V2-S01E01.blend`，在 Blender 的场景选择器中切换总片、摄影棚和吐片场景。总片音轨和照片已打包。片内时钟从 0 算帧，Blender 从 1 算帧。例如第 7 秒对应 Blender 第 211 帧，选段回弹对应总片第 365 帧。选段和第二集另有独立工程。手工改动应另存为新文件，程序重跑会更新同名正式产物。

## 系统结构

| 环节 | 实现与交接文件 |
|---|---|
| 项目和剧本 | `project.py` 管理 vagent.animation/2、完整分镜和 V1 封存。 `story.py` 按 direction.json 做中英关键词标注，记录歧义和原文证据。intents.json 将段落与角色、镜头对应，明确分镜情绪优先。输出 build/script-analysis.json |
| 资产 | `assets.py` 固定 ID、版本、声音和文件哈希。 `asset_loader.py` 通过 Blender 数据库装载集合，恢复层级绑定、手臂世界坐标 IK、羽毛形态键、毛发、道具、摄影机、灯光。开工和完工各核对一次角色外观 |
| 表演 | `performance.py` 提供有界通道、动作、微动和延迟混合。 `acting.py` 适配松鼠和鸭的脸、身体、尾部及卷毛。 `performance_demo.py` 验证预设 |
| 物理 | `physics.py` 实现解析弹簧、跟随、弧线与载荷转移。 `contact.py` 在变形后求梳理目标，`support.py` 锁定支撑脚。`physics_demo.py` 验证动作 |
| 喜剧时钟 | `timing.py` 编译八类节拍、重复、变速、分支、延迟、镜头与声音。先生成整数时间表，再按时间表求姿势和音频，避免两个独立时钟。 `rhythm.py` 管理三版实验 |
| 剧集 | `studio_pose.py` 保留原场景动作，`rebound.py` 编排干梳，`polish.py` 处理湿梳、转身和合照，`film.py` 编排增量剪辑。`visitors.py` 构造两位新客人，`guest.py` 编排镜头，`episode.py` 验证跨集复用。剧情和角色专属动作放在这些适配器中 |
| 渲染与声音 | `jobs.py` 调度白名单适配器和 Blender 子进程，`cache.py` 维护逐帧摘要，`blender_job.py` 运行 CPU Cycles。 `audio.py` 排列单声道原声并混成立体声。 `media.py` 封装 H.264、AAC 和封面，并以归一化互相关验证声音偏移 |
| 可编辑工程 | `editable.py`、`bake_job.py`、`bake_check.py` 将姿势和形态键烘焙、合成、打包，并另启进程重开核对 |
| 审片与发布 | `measure.py`、`checks.py`、`critic.py` 分别测量、汇总和判定。 `reviewer.py` 生成离线页。 `release.py` 隔离候选目录与已交付版本，`workflow.py` 负责阶段、批次和恢复。旧版 animation、wild、family、机器人 Critic 保留各自入口 |

## 复现和日常操作

以下命令从 Vagent 仓库根目录执行。本次机器使用 Blender 5.3.0、FFmpeg 9.1 和项目的 Python 3.11 虚拟环境。需要 ffmpeg、ffprobe 与 blender 在 PATH 中，中文示范标签需要中文字体。渲染针对竖屏 30 fps。机器上应预留数 GB 缓存并保证渲染期间供电。

```sh
V=.venv/bin/vagent
P=output/Animation-Studio/Curly-V2
"$V" animation v2 "$P" --phase assets
"$V" animation v2 "$P" --phase slice --preview
"$V" animation preview "$P"
```

首次从原片建立独立的试验工程，可用下面的命令。已有工程可直接跳过。初始化复制旧工程、原声、素材与独立源图，检查已审原片与 1,800 帧的一致性，生成锁定资产和可编辑配置。禁止把新目录指向 V1 或其子目录。

```sh
OLD=output/Animation-Studio/Curly-S01E01
P=output/Animation-Studio/Curly-V2-Experiment
"$V" animation v2 "$P" --phase init --source "$OLD"
```

按需运行各阶段，先看 `build/各阶段目录/preview.jpg` 再去掉 --preview。常规 render 命令执行第一集全片。也可直接用 `--phase all` 按顺序运行所有阶段。完整试验需保留第一集，第二集验收会读取其真实装载证明。

```sh
"$V" animation v2 "$P" --phase emotions
"$V" animation v2 "$P" --phase physics
"$V" animation v2 "$P" --phase timing
"$V" animation v2 "$P" --phase slice
"$V" animation render "$P"
"$V" animation v2 "$P" --phase guest --preview
"$V" animation v2 "$P" --phase guest
"$V" animation v2 "$P" --phase review
"$V" critic "$P" --video "$P/animation_v2_optimized_9s.mp4"
"$V" critic "$P"
"$V" animation library
```

### 调动作

1. 先读 [参数手册](animation-v2-controls.md)。项目配置在 config/，模板在 examples/animation/curly-v2/。动画脚本、舞台和角色适配器在 src/vagent/animation/v2/。分镜文字修改不会单独生成新的几何动作。
2. 调 `rebound.yaml` 中的停顿、过渡和延迟。保持主选段 270 帧，若增加停顿帧可从其他拍扣回。调整变体不受 270 帧限制。重新预览和渲染 slice，再运行 render 更新全片。
3. 调 `film.yaml` 中的插入区间、脚步、表演和冲击。镜头编号对应 animation.json。未选区间保持 V1 源图。预检拒绝控制区间重叠、错误落脚、绑定测量不一致及预设与剧情标记冲突。镜头可以单独设 lighting，键为灯具对象名，倍率大于零且不超过 4。机位见 guest.yaml 的 cameras 和分拍 camera。
4. 同一集的改版用单独工程目录保留上一版。通用的资产、表演和弹簧模块不需要知道集号。每次改版重新运行预览、检查、正式渲染和审片。

### 加下一集

复制 guest.yaml 到新项目的 config/guest.yaml，调整 id、title、story、角色站位、机位、分拍、镜头、反应和拟音。调用已有动作的变体可以只改配置。当前 guest 适配器支持双次升机、发现小客人、低头、合影这组镜头。该命令在各项目内输出固定的试片文件名，独立项目避免覆盖其他集。

新的表演或造型需要新场景适配器。可以按下列顺序扩展。

1. 为新客人确定唯一 ID、版本、尺寸、毛发和绑定。核心库见 library/registry.json、assets.lock.json、models/CurlyStudio.blend 和 sounds/。用 `assets.resolve(library, 'character.squirrel', version='1.0.0')` 查找素材。变更模型时在新的发布目录注册新版本，保留旧锁。不要只手改摘要。新集合要补充绑定、造型签名和对应的 Blender 载入测试。
2. 当前第二集的两位客人位于 visitors.py，带独立集合及版本；可从第二集 .blend 追加或再次调用 setup。它们未写回第一集的只读库。已验证多次装载的主角和道具仍使用第一集锁。长期使用的客人可另发资产版本。
3. 参考 `guest.py` 的 setup(ctx,spec) 和 pose(ctx,spec,f)。只在 setup 中造新物体，逐帧按绝对时钟更新变换与形态键。为新动作编写参数校验并在 jobs.SCENES、blender_job.py 允许列表和制作入口显式注册依赖。不要从配置动态执行任意 Python。
4. 在 signals 记录可观测目标、支撑脚、手持与接触窗口，补预览和随机跳转一致性测试。根据新片的时钟配置摄影机、灯光、配乐和输出文件名，扩展 Critic 证据映射与审片清单。新剧情仍需人工导演和镜头实现。

### 批量生产与恢复

队列路径相对于 YAML。本机以单队列逐项处理，避免多个 Blender 竞争内存。相同工程不要同时启动两个正式渲染。

```yaml
jobs:
  - {folder: ., phase: assets}
  - {folder: ., phase: slice, preview: true}
  - {folder: ., phase: film}
  - {folder: ., phase: guest}
```

```sh
"$V" animation batch "$P/batch-preview.yaml" --preview
.venv/bin/python -m pytest -q tests/test_animation_v2*.py tests/test_curly*.py tests/test_animation_studio.py tests/test_wild_adventure.py tests/test_wild_cycles.py tests/test_quality_critic.py --tb=short
```

每个任务更新同名 .results.json。失败项写原因，其他项继续。修正原因后重跑相同命令。按资产、画面指令、适配器源文件、Blender 版本与渲染规格建立缓存。仅改混音事件会复用画面；改动镜头内的动作配置会使该镜头失效。缺帧、错误哈希和测量损坏逐帧补算。编码和审片仍会重新执行。失败时查 logs/、build/cache/对应摘要/blender.log 及 build/editable/。正式命令先做临时交付，确定性检查失败不发布。普通文件替换出错会恢复已替换文件，断电后的整目录事务恢复仍需依赖基准和重跑。

### 质量判断

- 文件格式、完整解码、时长、帧数、采样点、版本、外观签名、目标位置、指定接触窗口内齿毛及头部网格重叠可直接测量。手部握点和脚底采用绑定与网格代理。情绪程序检查比较指令标签。
- 超出 45° 的眼睛朝向差、脚底高度或单帧滑动超过 1.5 mm、头部二阶位移超过 14 mm、眼位离开 2% 安全框、非切镜亮度差超过 19、停顿短于 4 帧或长于 45 帧属于复核信号。快速动作会触发信号。请回放标记前后各 6 帧。
- 仍需人看表情是否自然、笑点是否成立、视线是否易读、拍摄对象是否被挡、梳柄尾巴等其他表面是否穿插。音频相关验证编码偏移，主观音量与拟音质感仍需试听。此流程没有调用视觉模型。更换角色骨架或资产种类要新建适配和验收，系统不会把任意文本自动制成成片。
