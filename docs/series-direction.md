# 原创系列动画 · 默认画质与剧情编排

先用一句话说清观众会为什么发笑，或者会替谁着急。说不清就先改故事。沿用认可版的摄影和材质，把制作时间花在表演、动作路径、剪辑和反应上。

## 《卷卷照相馆》先选一种讲法

| 方案 | 第一眼要看懂 | 中间要发生 | 最后一拍 |
| --- | --- | --- | --- |
| 荒唐动作喜剧 `gag` | 卷卷正在认真解决一件小事。观众比他多看到一点麻烦 | 做错，补救，越补越糟。改变力度、方向、规模或输赢关系 | 让观众看到意外结果，稍停，再给角色反应或照片补刀 |
| 直白剧情 `story` | 主角想要的东西在画面里，谁在阻挡他也看得见 | 挫折改变判断。先看见线索，再犹豫，再换做法 | 给选择一个清楚的后果。用同一动作的前后变化收尾 |

轻剧情优先选动作喜剧。故事有明确愿望和选择时选剧情。可以兼有笑点和情感，先保住主线。在只写剧情的阶段也要写明观众能看到的动作。

### 笑点练习 · 请把木棍放下

1. **建立规则。** 小狗端坐在证件照背景前，嘴里横叼一根短棍。卷卷对着取景框比画，棍子两头都出了画。他抽走木棍，往画左一扔。小狗也从画左冲了出去。空凳转了半圈。
2. **第一次回来。** 卷卷转完对焦环，抬头。小狗从左边回来，叼着更长的树枝。树枝在门框上“咚”地卡住。它侧过脑袋，整根树枝竖起来，顺利进门。刚一摆正，树枝把卷卷扫到了画右。
3. **升级。** 卷卷爬起来，抡圆了把树枝扔出门，又赶紧关门、插销，拍掉手上的灰。背后的整扇门框跟着树叶一起晃。他还在慢慢扶正领结。
4. **兑现。** 门框连门一起向里倒，下面伸出一截小树。小狗正从外面倒退着把树拖进来。树杈兜起卷卷，他两脚在空中拼命蹬。尾巴落下，压到早已摆在地上的快门踏板。咔嚓。照片里小狗坐得端端正正，树上的卷卷和三只雏鸟一起张着嘴。

先在第一镜露出快门踏板和树上的鸟窝。门框倒向空地，留出小狗和卷卷的安全位置。把门框、树干、树杈、卷卷、踏板放在一张侧视草图里，核实接力方向。重复的每一遍都要产生新后果。

### 剧情练习 · 啾啾为什么不笑

啾啾主动跳上凳子，挺胸微笑。闪光一亮，她缩进翅膀里。卷卷举起笑脸玩具，她重新探头。**他刚把手伸向闪光灯，她就闭眼往后退。** 卷卷顺着她的视线看过去，转过灯头试了一下，自己也吓得缩成一团。他关掉闪光灯，拉开窗帘，把凳子挪到阳光里，然后退开。留一拍空白。啾啾自己把凳子往镜头前拉近了一点。照片定格在她睁眼笑的瞬间。

这一段的转折是她在灯亮之前就躲开了。删掉这一拍，卷卷换灯的原因就丢了。结尾留住她主动靠近的动作，观众能看到她重新放心了。

## 导演与剪辑检查

- 每镜写出一个主要动作、可见结果和接下一镜的线索。把“很感动”“终于懂了”换成眼神落点、手脚停顿和随后的决定。连续两个镜头只重复一个表情，就合并或改写。
- 跑、扑、飞、撞、滑、摔要看得见起点、路径、接触点和落点。必要时退到全景，动作落地再切近景。不要在关键接触瞬间切走或用白闪盖住因果。
- 切镜前后对照视线、运动方向、角色相对位置和道具归属。交接、松手、掉落、翻面必须有线索。道具需要角色拿着时，标明哪只手、手心朝向、抓点和释放时刻，按[制作经验](production-lessons.md)做交互预检。
- 续写《荒野之心》时先查[四季规划与续写指南](../examples/animation/wildheart/README.md)。开场接住上一集最后的地点、同行者和未解危机。先给出地形与去路，再给危险、反应和决定。大场面过后让观众重新看清谁脱险、谁被隔开、下一步去哪里。旁白不能替画面补回关键行动。
- **静音首看。** 不看台词和分镜说明，顺放一遍。动作喜剧要能指出预期在哪一刻被打破，哪一拍最好笑。剧情要能复述谁想做什么、为什么改主意、改变带来什么。看不清原因就补动作，等得不耐烦就缩铺垫，笑点被挤掉就拆镜或删次要动作。若只能复述漂亮画面，回到剧本。记录实际看见的细节，不能用程序通过代替观众反馈。

## 两套画质基准

| 系列 | 本地参考工程，位于 `output/Animation-Studio/` | 沿用的技术 |
| --- | --- | --- |
| 《卷卷照相馆》 | `Curly-Cinema-E05-3D-修正版` | 原生 1280×720 / 24 fps，逐帧。`Curly-V2/library` 锁定毛毡角色、`cinema_v3.players` 与 `cinema_v31.rig.coat`，暖窗光、冷补光、轮廓光，常规正交，追逐时可切透视。无对白、无字幕，拟音和动作同步 |
| 《荒野之心》 | `WildHeart-S01E01-Cinema` | 原生 1280×720 / 30 fps。四足骨架、毛发、Forest Light、透视景深、浅水和飞沫。追逐、示警、奔跑、坠落逐帧，安静镜头可一拍二，切镜重采。保持旁白、对白、字幕和环境声的时序 |

共同采用本地 Blender Cycles、2 samples、OpenImageDenoise、AgX Medium High Contrast、H.264 和 AAC 48 kHz 双声道。新集沿用参考工程的造型、材质、光影及合成做法。分镜、片长和动作按本集设计。两部认可版各有独立的导演与后期源码。参考卷卷工程的 `src/direct.py`、`craft.py`、`heroes.py`、`negative.py` 和荒野工程的 `src/scene.py`、`cast.py`、`forest_light.py`、`direction.py`、`finish.py`。复用前检查依赖、绑定和缓存。留好原工程，避免直接运行旧集的时间轴。

## 新集操作

在项目根目录执行。下面是新工程命令示例，实际制作时选择一条。已有季档案时，《荒野之心》优先用 `adventure`，编号分镜需要预先写好。

```bash
.venv/bin/vagent animation series curly --episode 6 --title '本集短标题' --out output/Animation-Studio/Curly-S01E06 --mood '午后斜射暖窗光、冷色天光补光、柔和浅景深'
.venv/bin/vagent animation series curly --episode 6 --mode story --out output/Animation-Studio/Curly-S01E06-Story
.venv/bin/vagent animation adventure examples/animation/wildheart/season.json --episode 1 --out output/Animation-Studio/WildHeart-Study --mood '清晨薄雾冷天光、树隙金橙逆光、f/1.8 浅景深'
```

0. **新场景/新剧集定调（Look-Dev，强烈建议在手工调灯前先做）**：灯光很难靠纯文字描述到位。开新场景或换氛围时，先生成或指定一张氛围参考图 `build/lookdev/mood_ref.png`（**仅作布光参考，绝不加载为 3D 贴图拉伸**），再让 Blender 严格对照它的**光向、色温、景深**调光并输出左右对照图 `build/lookdev/compare.jpg`：
   ```bash
   .venv/bin/vagent animation lookdev PROJECT --mood '氛围描述' --render-compare --rounds 2 --activate
   # 或已有参考图：
   .venv/bin/vagent animation lookdev PROJECT --ref mood.png --render-compare --rounds 2 --activate --write-blend
   ```
   核对 `compare.jpg` 左右两半的主光方向、暖冷色温对比和景深虚化一致后，加 `--activate` 激活，后续预览和正式渲染都会自动套用该布光规格。

1. 编辑 `animation.json`。用 `adventure` 建立的横屏工程把台词留在 `animation.json`，实际切镜编辑 `cinema.json`。`premise` 写一句话，`duration` 和 `start` 为秒，第一镜从 0 开始。每镜填写唯一 `id`、阶段 `beat`、可见动作 `text`、结果 `result`，第二镜起填写 `bridge` 说明怎样接住上一镜。`prompt` 是创作提示。四个阶段可各自扩成多镜，镜号和起点必须不同。荒野慢镜标 `motion` 为 `quiet`，快速动作不加这一标记。
2. 卷卷先做[整集创作评审](curly-editorial.md)。拿两个不同的决定或结局做比较，逐集运行 `animation editorial PROJECT --ai`。待复审或退回时，先改稿或独立复核。通过后再做粗动画。在本集工程装配角色、置景、相机、动画曲线与物理缓存，保存 `scene.blend`。从第 1 帧到 `round(duration × fps)`。使用打包资产，外置水体缓存放在 `build/*.pc2`。渲染器读取已装配场景，应用系列摄影参数，保留已有灯和机位，缺失时才安装基准灯组或机位。造型、特技和专属合成需由本集制作。程序不会从一句话生成角色表演。
3. 执行以下预检和静音预演。涉及手持物和交接时，先配置 `interaction_plan.json`，场景名用 `scene.blend`，用 `animation interactions PROJECT --plan-only` 和烘焙后的 `animation interactions PROJECT` 检查接触。实测失败会阻断正式渲染。预演前默认选择一个关键镜头做[同帧试拍和分层审片](visual-review.md)，可单独指定镜头、恢复中断或撤销调整。

```bash
project=output/Animation-Studio/Curly-S01E06
.venv/bin/vagent animation direction "$project"
.venv/bin/vagent animation preview "$project"
```

   中断后重跑原命令会自动复用已校验的底片。改动作或机位时，按[续渲和镜头返修指南](series-cache.md)处理局部变更，也可查看作品库缓存和可用空间。

4. 看 `build/series/preview.mp4` 的 640×360 静音预演。重做后再看。通过后用 `animation direction "$project" --review "实际看到的转折、笑点或行为变化"` 留下具体审看记录。卷卷还须由审片代理用 `animation editorial "$project" --stage preview` 提交带帧号的整集观察。改分镜、场景、PC2 缓存或替换预演文件会使原记录失效。只有实际看过才记录。
5. 准备和总帧数等长的 48 kHz 双声道 `build/mix.wav`，按[带声审片流程](video-review.md)执行 `.venv/bin/vagent video-review "$project" --stage preview --lang zh`，连续两轮通过后执行 `.venv/bin/vagent animation render "$project"`。检查 `build/series/candidate.mp4` 的动作、表演和声音。声明动作实测却缺少证据时，检查 `build/motion_candidate.mp4` 和同名报告，测量通过再验收。
6. 审片候选保留给本集后期。按参考版完成调色、闪光或天气层、字幕、封面和发布素材。核对最终 MP4、分镜和实测结果。每种语言的最终带声 MP4 通过 `video-review` 双轮审片后才可交付。卷卷在技术验收后用 `animation editorial "$project" --stage final` 提交最终画面和声音的审片记录，每集准备三平台发布文案。按[交付指南](animation-studio.md)归档并刷新作品库。渲染候选不会覆盖已有成片，也不触发上传。
