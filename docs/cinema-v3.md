# Vagent Cinema 3.0 · 本地动画制作

《卷卷照相馆 · 雨后的早晨》是第一套可重拍的室外镜头。卷卷抱着相机跑过湿街，急停后尾巴扫进水洼。镜头随飞溅俯向水面，先看见啾啾的倒影，再抬头拍下她。横屏 16∶9，无对白。参考片只用于比较质感，未用作画面、贴图或音源。

## 在已有 Vagent 中重拍

在仓库根目录运行，沿用本机 Python 虚拟环境、Blender 5.3、FFmpeg 和 ffprobe。渲染使用 Cycles CPU、OpenImageDenoise 与 AgX，声音由本地程序合成。Cinema 命令无需模型账户或联网。耗时、电力、硬盘与人工美术仍有成本。

```bash
p=output/Animation-Studio/Rain-Take02
.venv/bin/vagent animation cinema "$p" --phase init
.venv/bin/vagent animation cinema "$p" --phase preview
.venv/bin/vagent animation cinema "$p" --phase render
.venv/bin/vagent animation cinema "$p" --phase verify
.venv/bin/vagent animation cinema "$p" --phase pack
```

- `init` 只接受新目录或空目录。默认模板在 `examples/animation/cinema-v3/after-rain.json`。初次预览前可换成同目录的 `winter.json` 试光。
- `bake` 可单独生成带关键帧的 `AfterRain.blend`。预览和正式渲染会自动执行缺少的步骤。新建场景需通过资产校验，默认使用 `output/Animation-Studio/Curly-V2/library`。通过 `--library 目录` 选择同一版本的其他副本。
- `preview` 输出 384×216 单采样预览，关闭运动模糊，保留完整帧率、拟音和配乐。打开 `preview.html`。首次预览同时生成 `studio.html`。有成片后，这一页保留正式版。
- `render` 按工程宽高逐帧渲染。默认 1280×720、24 fps、8 秒、192 帧、每像素 4 次采样。正式片为 `animation_zh.mp4`，zh 仅是工作室的文件命名约定。附嵌入式海报、立体声 AAC、`shots.jpg`、`review.json` 和 `build/mix.wav`。工程在 Animation-Studio 下时自动刷新作品库。
- `compose` 只用校验通过的正式底片重新调色、混音和编码。改动 grade、title 或 shots 后可直接用它。拍摄参数改变或底片缺失时会拒绝合成。
- `verify` 对上次正式导出的影片、工程、混音和测量数据重新核验。角标和 UI 以 F000 起算，Blender 以 1 起算。按左右键逐帧查看，点击节拍跳转。编辑区只下载参数副本，替换工程参数前请先保存旧版。
- `pack` 复核后在工程内生成按内容编号的 ZIP。包含 project 下的影片、关键帧工程、未调色帧、声音与报告，library 下的锁定角色库，source 下的 V3 模块、模板和本手册。请保留现有 Vagent 仓库和依赖供再次运行。压缩包无需包含虚拟环境、其他剧集或运行日志。

解压到空目录。可直接打开 `project/studio.html` 或在 Blender 打开 `project/AfterRain.blend`。独立 Blender 文件包含动画和场景，镜面水滴后期、调色和混音由 Vagent 完成。在现有仓库中，设定解压目录后可核查或再次创作。

```bash
bundle=/path/to/unpacked
(cd "$bundle" && shasum -a 256 -c SHA256SUMS)
.venv/bin/vagent animation cinema "$bundle/project" --phase verify
.venv/bin/vagent animation cinema "$bundle/project" --phase compose
```

将解压所得 library 传给新项目的 `--library "$bundle/library"` 即可重新构建。手工修改 Blender 场景时请另存副本，自动流程会拒绝覆写散列不符的工程。

## 参数与模块

| 工序 | 可调字段与单位 | 代码位置和边界 |
|---|---|---|
| 角色与毛发 | groom.density 为增量倍率，length 用米，lay 调整方向 | players.py 延用卷卷、啾啾及相机，增加四肢和脚垫的附着式纤维。未模拟逐根湿毛 |
| 街景 | seed 控制建筑与铺地细节 | lane.py 按种子重建店面、街灯、路面及花盆，提供一处可复用街景 |
| 摄影和灯光 | camera.lens_mm 用毫米，aperture 是起始光圈值，shutter 是曝光占帧时长的比例。light 调整日光、天空、补光和曝光 | optics.py 使用 36 毫米画幅、面光源、跟拍、焦点与光圈关键帧。倒影焦点设在水面后方 |
| 表演与重量 | gait.steps 控制步数，stride 与 lift 用米，stance 用步周期比例，lag 用秒 | movement.py 与 players.py 计算支撑脚位置、重心、急停挤压、回稳、尾巴延迟、握点及眼神。当前动作按镜头编排 |
| 天气与水面 | weather.rain、snow、smoke、spray 为数量，ripples 控制波幅 | water.py 使用变形网格和抛体水珠，atmosphere.py 使用雨雪粒子与透明薄雾。未做流体求解、积雪与体积烟模拟 |
| 后期和声音 | grade 控制暖色、泛光、暗角、颗粒、镜头水滴与闪光。drop_center 是归一化坐标 | finish.py 做图像空间折射，score.py 按动作时钟合成立体声，delivery.py 编码 H.264 并完整解码检查 |

`events` 中 stop、splash、lens、peek、click 分别是刹停、触水、水滴到镜头、揭晓与快门时间，单位为秒。动作、相机和声音共用时间。shots 是审片标记，改文字不会改戏。project.py 约束时序、16∶9 尺寸、整数帧和参数范围。更改时长须同步检查事件与构图。默认模板只实现 after_rain 一种叙事。新剧情需要设计新的表演和调度，不能只靠替换标题。

## 连载与恢复

每个镜头使用独立目录。批量命令依次执行，单个工程失败会继续其余工程，最终返回非零状态。

```bash
.venv/bin/vagent animation cinema "$a" "$b" --phase preview
.venv/bin/vagent animation cinema "$a" "$b" --phase render
.venv/bin/vagent animation cinema "$a" "$b" --phase verify
```

先给 a、b 指定已初始化的工程路径。先试低分辨率，再选值得正式拍摄的版本。中断后重跑 render 即可。workflow.py 根据工程内容与脚本判断场景是否可复用，playback.py 按帧校验 SHA-256 并补齐损坏帧。build/archive 保留失效缓存。pack 用于保存已验收版本，修改动作前建议归档。多集共用同一份只读角色库，避免每集复制工作资产。整包归档另含资产副本，按需要选择保留。

measure.py 从保存后重新打开的工程逐帧回读。quality.py 检查脚垫和小腿相对地面的高度、支撑位移、相机握点、尾巴最低点、关键构图、空白和静止帧、AAC 编码前后波形偏移。握点误差无法证明手指无穿插。音轨偏移只验证编码过程。快速运镜也可能触发亮度变化提示，需要逐帧审片。毛发闪烁、眼神、动作是否有重量、笑点和拟音听感保留人工判断。

## 回归测试

```bash
.venv/bin/python -m pytest -q tests/test_cinema_v3_*.py
```

源码位于 `src/vagent/animation/cinema_v3/`。入口位于 `src/vagent/animation/cli.py`，作品库位于 `viewer.py`。V2 的像素检查和音轨检查保留原有默认值，Cinema 显式传入横屏比例和帧率。
