# Vagent 动画 V2 开发前审计

2026-12-16，P0。工作树起点为 b79c41f，包含未提交的 Curly 实现和其他既有修改。以下结论以制作机上的工作树、已交付影片和重新载入的 .blend 为依据。范围覆盖动画相关实现、入口、配置、测试、通用缓存和 Critic；语音、机器人、对话及第三方依赖只检查接口边界。未读取密钥或 .env，未触发语音合成、外部模型或发布。

## 已封存的证据

- 工作树下的原片为 `output/Animation-Studio/Curly-S01E01/animation_zh.mp4`，SHA-256 为 `b05a3583cbe06960a3fb2db37470810ce7513b7170eb1ba80dc6fac6a6c9443a`。FFprobe 读到视频与音轨均为 60.000 秒，1,800 帧，H.264 1080 × 1920 / 30 fps，AAC 48 kHz 双声道，附 JPEG。独立核对了 V1 全部 1,800 张连续 JPEG 的编号、尺寸和摘要。第 210–479 帧是 270 张原生 1080 × 1920 图，其余 1,530 张为 720 × 1280。
- `output/Animation-Studio/Curly-V2/baseline/manifest.json` 记录 127 份文件及 1,800 个逐帧摘要。已独立复制原片、第一集关键帧工程、预置资产库、原声音、源代码、时间轴与审片数据，并验证与原文件一致。原项目及 9 秒试片不作为 V2 写入位置。
- 现用 Blender 5.3.0、Python 3.11.8、FFmpeg 9.1。根据原工程 build 下 opening、middle、closing、print 四组日志，新增帧渲染用时合计 5,440.06 秒，单帧中位数依次为 3.76、3.53、3.62、2.49 秒。用户目录所在盘审计时约余 11 GiB。适合 CPU 单个渲染进程、批次复用、低清先行和断点续算。
- 基准回归执行 `.venv/bin/python -m pytest -q tests/test_curly*.py tests/test_animation_studio.py tests/test_wild_adventure.py tests/test_wild_cycles.py tests/test_quality_critic.py --tb=short`，51 项通过。日志见新工程 logs/P0.log。

## 架构和生产路径

`pyproject.toml` 注册 vagent.cli，提供 PyYAML、Pydantic、Pillow、NumPy、SciPy、SoundFile。config/default.yaml 定义通用音视频与口播等配置。Curly 的画幅、采样、时钟和事件实际由自身 Python 脚本决定。Blender 独立 Python 进程不能直接依赖项目虚拟环境的所有包。建议主进程校验和编译配置，Blender 只读标准 JSON 和本地资产。

| 入口与实现（相对 src/vagent） | 已具备 | 部分具备、缺口和可复用点 |
|---|---|---|
| cli.py、animation/cli.py、animation/board.py、family.py、timeline.py、score.py、render.py | 普通动画具备规则拆稿、类型化分镜、16 种动作、4 种心情、7 种机位、声音时间轴、Three.js、封装和验证 | 通用动物列表为狐、兔、熊。时钟按口播推进，无法直接排无对白反应。复用 CLI、媒体检查和作品库，保留原路由 |
| animation/wild.py、cycles_wild/frames.py、scene.py、editor.py | 另有季档、按操作选择曝光步长、PC2 与 Cycles 编辑工程；motions/timeline.py 有独立运动采样 | 四足、机器人各有专用绑定。借鉴内容寻址和按绝对帧采样。Curly 目标固定每秒 30 帧 |
| animation/curly/project.py、full_project.py、full_production.py | 样片和全片分别为 vagent.curly/1 与 vagent.curly.episode/1。12 段剧情和声音说明、逐帧播放、可导出备注 | 原始素材 ZIP 未接入，按创作稿重建。CLI 限定 pilot 或 render。备注与动作实现独立，不能驱动重排，缺少结构化节拍编译与新集入口 |
| curly/film_frames.py、film_stage.py、ep01_slice.py、water_scene.py、reversal.py、reunion.py、print_gag.py | CPU Cycles 三采样逐帧，主摄影棚 0–1633，独立相纸 1634–1799。片尾嵌入合照。film_edit.py 烘焙动作及相纸形态键，组合两场景和混音 | 分镜路径和表演直接依赖集内绝对秒数。全片手工复用试片。按故事插件保留这些机位与舞台，分离角色动作、物理和节拍 |
| curly/cast.py、feather.py、felt.py、studio.py、kit.py | 层级物体、双连杆 IK、视线、眉眼、口腔、肢体、尾巴、羽毛的 Yield 和 Smooth 形态键、短绒、缓动与阻尼弹簧 | 关节控制可提取，缺少通用情绪库、强度/延迟混合、多表情口型和小鸭细节。动作交接、耳朵、地面和手持接触缺统一约束。现有尾巴是整体旋转，毛发不做独立求解 |
| curly/library_assets.py、bake.py、catalog.py | 无关键帧 CurlyStudio.blend 含七个独立集合，有资产页和原声文件 | 只提供手动追加。setup_scene 清场重建。未提供稳定 ID、版本锁或运行时回绑。导入须恢复右臂三节点世界空间、材质引用、羽毛与浮尘参数 |
| curly/sound.py、score60.py | 89 份独立音频，原创乐器与拟音，采样点时间表，7–16 秒逐采样复用 | 样片 sound.read_clock 透过 AST 共享 BEAT_* 中的 12.05 秒回弹和 12.13 秒眉音。其他拨弦和 60 秒段落另写时码。需要同一事件生成音效、角色延迟、镜头和审片标记，支持停顿、重复升级与 A/B |
| cache.py、curly/production.py、full_production.py、film_frames.py | 通用缓存原子写，试片含六个代码文件的摘要，全片按缺帧补渲 | 全片仅判尺寸和 JPEG 尾，底层甚至可跳过错误尺寸的旧图。代码、参数、模型、混音或时序变动存在误命中。应按版本、镜头和帧失效、独立校验每个产物 |
| qa/critic.py、qa/semantic.py、animation/viewer.py、curly/check_edit.py、verify_film_edit.py | 语义审查与物理测量已有区别；支持封面、解码、时长、音频相关、选帧、编辑文件重开、羽毛与纸角检查 | 默认 Critic 预期 storyboard.json、旁白和 robot2 混音。V1 十点音轨互相关能验证压缩偏移，无法单独证明画面事件与拟音同帧。作品库按格式白名单识别。新增专用审查、测量证据和人工复核入口 |

## 实测的质量瓶颈

1. 以 Blender 只读重新载入正片。按 9 秒段内从零计数的 44–76、83–118 帧，在每根梳齿轴线上等距取 9 点，测到形变后羽毛三角网格表面的最短距离。共 69 帧，中位 6.634 mm，最大 8.330 mm，57 帧超过 5 mm。齿半径约 1.4–2.4 mm，该值是代理距离，不能当作接触压力。代码和结果在 build/audit_v1.py、build/v1_contact.json。另在试片重开检查中，两次梳理实际网格交叠仅 3/33 和 0/36 帧，而手腕最大目标误差约 0.00006 mm。优先从形变网格求梳齿目标再反推手腕，独立测量两者。
2. 试片 BEAT_BOING 为 5.05 秒，BEAT_SHOCK_LAG 为 5.13 秒。眼皮、眉、口、身体等在局部 153→154 帧共同切换。需分部编排并允许回稳。原脚垫与地面约有毫米级偏差，移动根节点时不能假设脚始终贴地。原片烘焙工程 780–1229 帧卷卷右脚水平移动范围约 84 mm，其中第 1122→1123 帧移动约 10.6 mm，足高不变，存在滑步。
3. 只读打开两份基础库，两份摘要均为 ae32b8ccdb66340e77d60395dc2b3532a0a3113b00ac0895d5235a553abfb5aa。共 292 对象、41 材质、15 组毛发曲线、130,600 根短绒，无 Armature、无动作。卷卷 98、啾啾 55、红梳 17、凳子 9、相机 15、棚景 97、拍摄机位 1。应保留现有层级绑定并直接装载，避免改造角色外观。

## 实施与验收顺序

- P1 建立版本化集合和声音注册、指纹校验与可运行的 Blender 适配器，跨进程读库并重测绑定。
- P2 以通用采样器和角色映射实现 15 种表演，逐项预览后制作演示片。
- P3 增加质量、阻尼、形变、接触与次级动作计算，实渲物理演示。
- P4 编译八阶段节拍到帧和采样点，比较同一笑点三种时序。通用模块不引用某一集剧情。
- P5 集成 9 秒完整动作。基准直接截取原片第 210–479 帧，与新版同时审查。自动检查时间、身份、代理几何与测量变化，叙事匹配、遮挡、穿毛等保留目检。
- P6 用明确锁定的未改镜头做增量合成，实际重算改动镜头与对应声音，输出完整 60 秒版本及审片证据。
- P7 新剧情调用同一资产版本，检查无重复建模、镜头配置与缓存恢复。交付配置、测试日志、标准资产、视频、对照和操作手册。所有阶段使用独立输出，不写回 V1。
