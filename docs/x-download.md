# 导入 X 参考视频

从 Vagent 根目录执行 `vagent x download`。支持公开的 X 和 Twitter 帖子，整帖会保存其中可下载的所有视频。加上 `/video/N` 只取指定位置。输入要带 `https://` 或 `http://`，分享参数会自动去掉。以下网址都是格式示例，使用时换成实际帖子。

```bash
.venv/bin/vagent x download 'https://x.com/artist/status/123456789'
.venv/bin/vagent x download 'https://x.com/artist/status/123456789/video/2' 'https://twitter.com/artist/status/987654321'
.venv/bin/vagent x download --batch links.txt --json
```

清单用 UTF-8，一行一个链接，允许空行和以 `#` 开头的注释。可以混合传入命令行链接和清单，程序按顺序处理。用 `--batch -` 从标准输入读取。

## 本机依赖

需要 yt-dlp、ffmpeg 和 ffprobe。程序优先使用当前 Python 环境里的 yt-dlp，再查找系统 PATH。已有可用工具即可直接运行。macOS 缺少依赖时可执行 `brew install yt-dlp ffmpeg`，也可以用 `.venv/bin/python -m pip install -e '.[x]'` 安装 Python 版 yt-dlp 并单独安装 FFmpeg。

下载器忽略个人 yt-dlp 配置，不读取浏览器登录信息。登录限制、地区限制、帖子删除、没有视频或访问频率受限均可能导致下载失败。遇到站点接口变化时，先更新 yt-dlp 再重试。

## 保存与复用

默认目录为项目根下的 `references/x/`，已排除在 Git 之外。在 `config/local.yaml` 中设置 `paths.references` 可更换参考素材根目录，X 素材仍放在其 `x/` 子目录。命令行 `--out 目录` 可直接指定本次 X 素材库。去重以同一个素材库为范围。

- `<SHA256>.mp4` 保存视频。yt-dlp 在可访问的格式中优先选高分辨率，其次比较帧率与码率。有独立音轨时自动合并。最高画质无声且只有低清版本带声音时，保留高清画面并提取低清版本的音轨。FFmpeg 优先复制原始音视频流，封装失败时先尝试只转音频，最后尝试 H.264 与 AAC。无声视频保留无声。ffprobe 校验输出容器、视频流、尺寸和时长。
- `sources/<帖子ID>.json` 对应整帖，`sources/<帖子ID>-video-<位置>.json` 对应指定视频。记录中含规范化链接、帖子 ID、保存时间和视频清单。每项含文件名、SHA-256、媒体 ID、尺寸、时长和编码，并在可用时记录作者、标题、发布时间和格式 ID。文件名相对素材库根目录。
- 再次导入同一帖子或同一指定位置时，程序先校验文件哈希，完整则跳过网络请求。文件缺失或损坏时重新下载。整帖和指定位置是独立请求，因为照片也可能占据媒体位置。不同请求取得字节相同的 MP4 时，保留各自来源并共用一个文件。重新编码或剪辑过的视频可能具有不同哈希。
- 每个请求先在临时目录中准备全部视频，成功后写入来源记录。整帖中有一段失败时不会把整帖标记为完成。可直接重跑同一批清单。

## 批处理与 Python 接口

`--json` 输出 `directory`、`counts` 和 `results`。按输入链接计数，一条记录可以有多个视频。`index` 从 1 开始。`downloaded` 表示至少新增或修复一份视频，`duplicate` 表示复用已有文件，`failed` 带错误原因。单条失败不影响后续链接。全部成功或去重时退出码为 0，部分或全部下载失败为 1，缺少输入或无法读取清单为 2。

```python
from vagent.references.x import download, download_many

result = download("https://x.com/artist/status/123456789")
for item in download_many(["https://x.com/artist/status/987654321"]):
    print(item["index"], item["status"])
```

在项目根目录运行 `.venv/bin/python -m pytest -q tests/test_x_download.py`。集成测试用本地生成的音视频和 yt-dlp 元数据夹具选择画质、合并音轨、解码 MP4，另测多视频和无声片段。不依赖在线帖子。
