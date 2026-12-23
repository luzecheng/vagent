# Animation Studio 的 Metal 渲染引擎

在 macOS 上，Metal 可用于程序化几何动画、科幻短片和动态装置。引擎使用 GPU 实例化、透明物体深度排序、灯光、雾、景深和辉光。已有 Blender、WebGL、机器人及系列工程沿用自己的渲染流程。Metal 读取本地 JSON 分镜，不能直接打开 `.blend`，也不自动将自然语言转换为角色动画。

## 快速试拍

在 VAgent 根目录运行。渲染需要 macOS、可供当前进程使用的 Metal GPU、Xcode Command Line Tools、FFmpeg 和 FFprobe。原生代码、着色器、[示例分镜](../src/vagent/animation/metal/example.json)均随 VAgent 包分发。验收分镜和查看已有视频可以离线进行。

```bash
project=output/Animation-Studio/MyStarCore
.venv/bin/vagent animation scaffold --engine metal --out "$project"
.venv/bin/vagent animation direction "$project"
.venv/bin/vagent animation preview "$project"
```

省略输入时创建四秒双镜头示例《星核唤醒》，附带按动作编排的立体声混音。打开工程内的 `studio.html` 查看逐镜播放页。已有工程根据 `animation.json` 的格式自动选择渲染器。也可显式指定 `--engine metal` 核对路由。设备不可用时会报错，不会替换原有渲染器。

## 自己编排一部短片

将下方示例另存为 `scene.json`。它在两秒内让玻璃块升起并绕 Y 轴转过 90 度。首帧和末帧是第 0 和 47 帧。

```json
{
  "format": "vagent.metal/1", "engine": "metal",
  "title": "升起", "lang": "zh", "fps": 24, "width": 1080, "height": 1920,
  "shots": [{
    "id": "lift", "frames": 48, "text": "玻璃块从地面升起。",
    "camera": {"eye": [1, 1.6, 6], "target": [0, 1.2, 0], "width": 3.4},
    "light": {"warmth": 0.1, "keyframes": [{"frame": 47, "warmth": 0.95}]},
    "objects": [
      {"kind": "ground", "position": [0, -0.1, 0], "size": [32, 0.2, 32], "color": "#153041"},
      {"kind": "glass", "position": [0, 0.5, 0], "color": "#66ddff", "emission": 1,
       "keyframes": [{"frame": 47, "position": [0, 2, 0], "rotation": [0, 1.5708, 0], "ease": "smooth"}]}
    ]
  }]
}
```

```bash
project=output/Animation-Studio/Lift
.venv/bin/vagent animation scaffold scene.json --engine metal --out "$project" --mix soundtrack.wav
.venv/bin/vagent animation preview "$project"
```

自定义分镜可先省略 `--mix`。带声预审前在 `build/mix.wav` 放入与时间轴等长的 48 kHz 双声道 WAV，上例为每声道 96,000 个采样。只更换声音会使带声预审失效，画面底片仍可复用。

| 字段 | 含义 |
| --- | --- |
| `width`、`height` | 各 128 至 4096，取 4 的倍数。静音预演的宽高各减半 |
| `fps`、`frames` | 支持 24、25、30、48、50、60 fps。各镜正整数帧数相加得到全片长度 |
| `id`、`text` | 镜号唯一，说明文字用于分镜页和审片，不会烧入画面 |
| `camera` | 位置 `eye`、目标 `target`、目标平面可见宽度 `width`、侧倾 `tilt`、景深 `dof` |
| `light` | 主光方向 `key`、局部灯位置 `lamp` 与功率 `power`、冷暖 `warmth`、雾 `fog`、天光 `sky`、曝光 `exposure` |
| `kind` | `box`、`glass`、`sphere`、`cylinder`、`ground`、`shadow`、`flare` |
| 变换与材质 | XYZ 坐标，Y 向上。`position` 是中心，`size` 是全尺寸，`rotation` 为弧度。圆柱沿 Y 轴，直径取 X 尺寸。`color` 用 #RRGGBB，支持 `metallic`、`emission`、`opacity` |
| `keyframes` | 镜内帧号从 0 起，严格递增。可分别控制镜头、光照和物体属性。目标关键帧的 `ease` 为 `linear`、`smooth` 或 `hold` |
| `repeat` | 设置 `count`、每次位移 `step`、转角 `turn` 和延迟帧数 `delay`。可绕 XZ 圆环设置半径 `radius`、初始相位 `phase` 和角速度 `spin`（弧度每秒）。每镜最多 4096 个实例 |

分镜只声明数据。项目可以控制物体和动画，原生程序和着色器来自安装包。新版中，碎裂、碰撞和生长需要由作者编排关键帧或阵列，未提供 Blender 骨骼、毛发、流体求解或任意网格导入功能。

## 续渲、返修和交付

在 Studio 工作台的“素材任务”中选择“区间预演”。Metal 工程默认使用原始分镜、原始帧率和一半宽高。预演从当前镜头的第一帧开始，到下一镜第一帧之前结束。区间样片单独保存，不替代全片预审，也不会覆盖已确认的全片底片。

中断时重跑原命令。更新分镜后先重新预演，按镜号自动检查变化。也可以强制重绘某一镜。例如示例工程第二镜使用 `animation preview "$project" --rerender-shot orbit`。分镜时长变化会影响后续镜头的绝对帧号。缓存校验包含图像尺寸、渲染版本、镜头参数、帧号和文件摘要。使用 `animation cache "$project" --json` 检查[共享限额及磁盘余量](series-cache.md)。

静音审看时核对接触动作、镜头衔接和构图。记录自己的观察后按[带声审片流程](video-review.md)进行预审。下面的 `note` 应为本次实际观看的观察记录。审片表只在逐轮看完并听完对应 MP4 后填写。

```bash
.venv/bin/vagent animation direction "$project" --review "$note"
.venv/bin/vagent video-review "$project" --lang zh --stage preview --template > "$project/preview-observations.json"
# 审看 build/series/preview_audio_zh.mp4 并填写上面的表
.venv/bin/vagent video-review "$project" --lang zh --stage preview --submit "$project/preview-observations.json"
.venv/bin/vagent animation render "$project"
.venv/bin/vagent video-review "$project" --lang zh --template > "$project/final-observations.json"
# 审看 animation_zh.mp4 并填写成片表，准备和审校 publish_notes_zh.md
.venv/bin/vagent video-review "$project" --lang zh --submit "$project/final-observations.json"
.venv/bin/python skill/make-video/clean_output.py "$project" --go
```

英文项目将语言及文件名中的 `zh` 换成 `en`。预审和最终审片分别绑定所看文件。修改混音、预演或分镜后需重新确认当前版本。命令只在本地生成文件，高清片位于工程根目录，交付另存至 `output/视频成品`。
