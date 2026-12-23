# 横屏系列续渲和镜头返修

《荒野之心》和《卷卷照相馆》的横屏系列流程在静音预演和高清候选渲染时自动保存底片。适用于调用 `series_render.produce` 的分集脚本和标准系列命令。独立的流式编码脚本、后期和历史 MP4 不会生成这份缓存。

## 中断后继续

重新执行该集原来的预演或渲染命令。保留原工程路径和该集指定的摄影脚本。首次运行会逐帧积累底片。中断前通过相机校验的帧可以复用，缺失、内容不符、损坏或大小不符的帧会补画。静音预演与高清候选各存一份。比如 30 张采样底片完成 12 张后中断，输入不变且缓存完整时只补 18 张。

启动时终端显示复用、待渲和回收数量。查看 `build/series/preview_cache.json` 或 `build/series/candidate_cache.json` 的 `shots` 可定位到每个镜头。这是开工时的计划。查看实际已落盘数量用 `animation cache`。采样底片数可能少于成片帧数，慢动作镜头可以让一张底片连续显示两帧。每次仍按完整时间线编码并验证 MP4。

## 只返修指定镜头

下列命令在 VAgent 仓库根目录执行。将 `project` 设为当前工程目录，把 `s02` 换成实际分镜中的 `id`。标准工程查 `animation.json`，另有导演分镜时查 `cinema.json`。

- 只调焦距、曝光或构图时，用[同帧试拍](visual-review.md)确认调整。下次预演会自动补画发生变化的镜头。
- 调整动作、道具位置或模型时，把主场景另存为同目录、同完整时间线的独立文件，如 `turn-v2.blend`。在该副本里修改，保持主场景和共享缓存不变。绑定后，试拍、静音预演和高清候选都会为该镜使用副本。

```bash
.venv/bin/vagent animation shot-scene "$project" --shot s02 --file turn-v2.blend
.venv/bin/vagent animation preview "$project"
```

可重复传 `--shot` 指定多个镜头。用 `animation shot-scene "$project" --shot s02 --clear` 恢复主场景，修订文件会保留。更换版本时宜用新文件名，便于沿用其他镜头已确认的摄影调整。主场景变化后须核对并撤回旧绑定。带道具交互实测的工程需要在主场景返修并重新实测。

当输入没有变化，但希望强制重算某镜时，在标准 `preview` 或 `render` 后加一个或多个 `--rerender-shot`。其他缺失或失效的底片也会补齐。

```bash
.venv/bin/vagent animation preview "$project" --rerender-shot s02
```

改动主场景、共享 PC2、全局灯光、采样时间线或渲染器会让整集对应阶段重算。对于无法核对的外部资源，如未打包的图像序列，主场景会退回完整渲染，修订场景则需先打包或烘焙。

画面修改后重新按[系列导演流程](series-direction.md)检查静音预演，并在高清渲染前完成[带声预审](video-review.md)。只换混音可复用画面，新混音仍须重新通过带声预审。交付前仍须审核最终带声文件。

## 空间管理

作品库的 `.vagent-series-plates-v1` 目录默认共享 **3 GiB** 缓存额度。开工时根据待补底片和整段编码估算所需空间，另外预留 **1 GiB**。系统优先回收最早写入的旧底片，保护本次需要复用的帧。预计清完仍不够时会在开工前报告缺口，保留断点。工作中允许临时超过缓存额度，任务结束或普通中断后按额度回收。缓存被回收的镜头下次会重算。

```bash
.venv/bin/vagent animation cache "$project"
.venv/bin/vagent animation cache "$project" --json
```

如需调低当前终端后续任务的共享额度，可按 MiB 设置正整数，并在作品库空闲时执行清理。以下示例设为 2 GiB。

```bash
export VAGENT_SERIES_CACHE_MIB=2048
.venv/bin/vagent animation cache "$project" --trim
```

`--trim` 只在额度超限或磁盘余量不足时回收可识别的底片及对应校验记录，范围为整个作品库。它不会清空工程目录、场景、混音、审片证据或成片。
