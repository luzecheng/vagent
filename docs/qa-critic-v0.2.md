# vagent V0.2：AI Video Quality Critic

## 现有能力审计

现有 `vagent check <episode>` 已覆盖：MP4 编码/分辨率/帧率/音轨、成片时长、字幕时间轴、字体缺字、布局记录、响度、静音、合规扫描和封面安全区。它属于渲染管线的确定性验收，不会把 storyboard 的画面意图与 MP4 逐镜头比较，也不提供统一的“时间点—原文—证据—负责模块”问题结构。

本版本新增独立的只读 critic，不替代、不修改 `vagent check`，也不引入 Director Agent、远程模型或付费 API。

## 调用

```sh
PYTHONPATH=src .venv/bin/vagent critic <episode> \
  --video <episode>/robot2/robot2_portrait.mp4
```

不传 `--video` 时使用 `robot2/` 下找到的第一条 MP4。报告写入 episode 根目录，文件名带 MP4 stem，避免中英文报告互相覆盖：

* `quality_critic_<video-stem>.json`
* `quality_critic_<video-stem>.md`

抽样帧写入 `qa/critic_frames_<video-stem>/`。

## 检查边界

确定性检查包括：MP4 视频/音频流存在性、音视频与 timeline 时长差、字幕越界/重叠、混音 RMS/峰值/静音比例，以及按镜头抽样帧的像素相似度。

像素相似度只是“画面变化很小”的证据，不等于无意义重复。视觉语义是否匹配 storyboard、动作是否缺失、字幕是否真的烧录到画面，都被明确输出为 `unknown` 或 `needs_review`，不会被模型猜测冒充事实。

## 真实验证

已对 `2026-11-17_高标准与创造过程` 的中文竖屏和英文横屏 MP4 运行。两版均未发现确定性的文件、音频时长或字幕时间轴错误；中文报告标出 4 个画面相似度人工复核信号，英文报告标出 2 个。两版各有 8 个镜头的视觉语义判断和 1 个动作判断为 `unknown`。

## 已知限制、假阳性和假阴性

* 假阳性：静态构图、字幕淡入淡出或同一场景中的有意停顿可能触发画面相似度复核。
* 假阴性：抽样点之间发生的短暂动作、字幕实际烧录错字、细粒度语义错配可能不会被发现。
* 当前没有 OCR，也没有本地视觉语言模型；因此不能证明画面表达了“粗稿—打磨—成长”等概念。
* 音频检查使用最终混音 WAV 的基础电平统计，不替代现有更完整的响度检查。
