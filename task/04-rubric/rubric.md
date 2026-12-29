# 验收 rubric · 溯壑便携净水壶 10 秒介绍动画

本文件是判据的唯一出处：`04-rubric/check.py` 逐条读这里的「参数」行做断言，输出每条的 pass/fail 与实测值。
三组共 14 条：视觉 4 条、功能 6 条、定量 4 条。每条写明判定办法、达标条件（是或否）和参数。
标题括号里的 R 编号对应 `01-brief/需求原文.md` 的 R1–R9。

各条判据用到的取样区坐标是判定办法的一部分，写在 `check.py` 顶部的常量里（`REGIONS`、`V2_ZONES`、`V4_ZONES`、`PRICE_BOX`、`PATCHES`）。

判据与实现一一对应：网页是 Canvas 2D 的 `window.renderFrame(n)`，成片是 Pillow 逐帧绘制后编码的 MP4，
两套实现读同一份分镜时间轴（`02-inputs/*.csv` → `03-reference/src/shot_data.js`）。

## 视觉（4 条）

### V1 画布与控件同屏、无横向溢出（R1）

- 判定办法：Playwright 以 1440×900 与 1280×720 两种视口打开页面，量 `documentElement.scrollWidth` / `clientWidth`，以及画布和控件区（按钮、时间轴、镜头段）的包围盒。
- 达标条件：两种视口下 scrollWidth ≤ clientWidth，画布与控件区都完整落在视口内且互不重叠，是；否则否。
- 参数：`viewports=1440x900,1280x720`

### V2 第 4.5 秒帧标题区与卡片两两分离（R4）

- 判定办法：`renderFrame(135)`，在标题区与三张卡片各自的取样区里（取样区见 `check.py` 常量 `V2_ZONES`），按「与该行首像素的差超过 ink_tol」取非背景像素，求四个包围盒与像素数。
- 达标条件：四个包围盒都有内容（各 ≥ min_ink_px 像素），且两两之间的最小间距 ≥ min_gap_px，是；否则否。
- 参数：`frame=135; ink_tol=16; min_ink_px=300; min_gap_px=12`

### V3 末段价格条完整、内容不出画（R6）

- 判定办法：`renderFrame(285)`，在价格条区域（取样区见 `check.py` 常量 `PRICE_BOX`）数琥珀色（#F4C95D，容差 amber_tol）像素，并对整帧取非背景像素的包围盒。
- 达标条件：琥珀色像素 ≥ amber_min_px 个（价格字样在场），且包围盒四边距画布边缘都 ≥ safe_margin_px，是；否则否。
- 参数：`frame=285; ink_tol=16; amber_tol=40; amber_min_px=150; safe_margin_px=40`

### V4 标题与卡片文字对比度（R4）

- 判定办法：`renderFrame(135)`，对标题区、每张卡片的标题行与说明行共七个取样区（取样区见 `check.py` 常量 `V4_ZONES`），分别取亮度第 99.9 百分位（文字色）与中位数（底色），算 WCAG 对比度。取 99.9 而不是 99，是为了让笔画很细的字体（例如宋体）下也能取到文字本色。
- 达标条件：七个取样区的对比度都 ≥ min_contrast，是；否则否。
- 参数：`frame=135; min_contrast=4.5`

## 功能（6 条）

### F1 两种打开方式与按帧确定性（R1）

- 判定办法：Playwright 分别用 file:// 与静态站点（`python -m http.server`，127.0.0.1 随机端口）各打开一次；监听 console error、pageerror 与全部请求；调用 `window.renderFrame(n)` 逐帧渲染 0–299；同一帧号在穿插其它帧之后渲染两次，比较画布数据；对 0.5、3、6、9.5 秒对应的帧数非背景像素；量静态站点下画布与控件区的包围盒。
- 达标条件：无 console error、无 pageerror、无对外请求；300 帧全部可渲染；同一帧号两次渲染的画布数据相同；四帧的非背景像素都 ≥ min_ink_px；静态站点下画布与控件同屏，是；否则否。
- 参数：`sample_frames=15,90,180,285; ink_tol=8; min_ink_px=500`

### F2 播放与暂停（R2）

- 判定办法：把页面的 `performance.now` 换成可控时钟；`renderFrame(0)` 后点「播放」，时钟步进 step_ms；再点「暂停」，时钟再步进 step_ms。
- 达标条件：播放后帧号从 0 推进到 step_ms × fps ÷ 1000；暂停后帧号停住不再变化，是；否则否。
- 参数：`fps=30; step_ms=1000`

### F3 拖到第 120 帧暂停后再播放从第 120 帧继续（R2）

- 判定办法：真实鼠标拖动时间轴到第 120 帧附近，再用方向键微调到正好 120；确认处于暂停；点「播放」，时钟步进 step_ms。
- 达标条件：拖动后帧号为 120 且已暂停；点播放后帧号不回到 0，步进后恰为 120 + step_ms × fps ÷ 1000，是；否则否。
- 参数：`frame=120; fps=30; step_ms=1000`

### F4 时间轴镜头段与镜头跳转（R2、R3）

- 判定办法：数时间轴下方的镜头段按钮，量每段宽度并与镜头时长比对；暂停状态下依次点击五段，读当前帧号。
- 达标条件：镜头段为 shots 段，宽度与各段时长成比例（误差 ≤ width_tol_px）；点击第 k 段后帧号等于该段首帧，是；否则否。
- 参数：`shots=5; start_frames=0,51,129,183,249; width_tol_px=1.5`

### F5 分镜数据一致、规格按 reveal_s 逐行出现（R3、R5）

- 判定办法：把 `tools/build_shots.py --seed` 重跑到临时目录，与 `02-inputs/*.csv`、`03-reference/src/shot_data.js` 逐字节比对；核对两份 CSV 的表头与行数、页面镜头段个数；逐帧找右侧卡片区清空的第一帧，再找每行规格首次出现的帧。
- 达标条件：重跑结果与仓库文件逐字节相同；表头逐字相符，行数为 shots / specs；卡片区在 cards_clear_frame 清空；四行规格首次出现在 rows_first_visible，是；否则否。
- 参数：`shots=5; specs=4; cards_clear_frame=198; rows_first_visible=199,211,223,235; row_tol=2`

### F6 首末帧边界（R7）

- 判定办法：`renderFrame(0)` 逐行比较像素是否同色；比较 `renderFrame(-5)` 与 0、`renderFrame(300)` 与 299、`renderFrame(298)` 与 299、`renderFrame(0)` 与 299 的画布数据，并读越界帧号之后的帧读数。
- 达标条件：第 0 帧每行像素同色（行内最大差 ≤ row_tol，即纯背景）；越界帧号被钳制到首帧或末帧（画布数据与读数都是帧 0 / 帧 299）；末两帧相同（已收束）；首末帧不同，是；否则否。
- 参数：`row_tol=2`

## 定量（4 条）

### Q1 MP4 规格（R8）

- 判定办法：`ffprobe -count_frames` 读视频流的编码、像素格式、宽高、帧率、帧数与时长。
- 达标条件：编码与像素格式、宽高、帧率、帧数相符，时长与 duration_s 相差不超过 duration_tol，是；否则否。
- 参数：`codec=h264; pix_fmt=yuv420p; width=1280; height=720; fps=30; frames=300; duration_s=10.0; duration_tol=0.02`

### Q2 镜头切换帧号等于 start_s × 30（R3）

- 判定办法：网页逐帧渲染 300 帧、MP4 解码 300 帧，各取两处始终是背景的取样区（画布顶部左右两角）算平均色，找相邻两帧色差超过 patch_jump 的帧。
- 达标条件：两套实现的跳变帧都恰为 cut_frames，没有其它跳变帧，是；否则否。
- 参数：`cut_frames=51,129,183,249; patch_jump=4.0`

### Q3 网页与 MP4 抽帧一致（只比对非文字块）（R8、R9）

- 判定办法：对 frames 里的每一帧，网页画布与 MP4 解码帧逐像素求绝对差，再按 block_px × block_px 分块；与该帧文字包围盒（网页绘制时记下，`Storyboard.textBoxes()`，外扩 text_pad_px）相交的块不参与比对，只在剩下的非文字块上求平均绝对差与分块最大值。文字块不参与比对，是因为文字字形随系统字体变化：成片是用导出机器的字体画的，本机浏览器字体不同（例如 macOS 的 PingFang SC、Linux 的 Noto Sans CJK SC）时文字块必然有差异。文案内容与位置由结构检查 S-09（两套实现的文案表、版式表与需求原文一致）守住。
- 达标条件：每一帧参与比对的块数 ≥ min_blocks，非文字块平均绝对差 ≤ max_mad，且非文字块的分块最大值 ≤ max_block_mad，是；否则否。
- 参数：`frames=15,45,90,135,180,255,285; max_mad=2.5; max_block_mad=12; block_px=40; text_pad_px=4; min_blocks=300`

### Q4 入场对齐（R4、R5、R6、R9）

- 判定办法：对壶身、标题、三张卡片、四行规格、价格条、口号共 11 个元素，在各自取样区里（取样区见 `check.py` 常量 `REGIONS`）找「首个可见帧」（区域内出现非背景像素的第一帧）与「到位帧」（区域此后连续三帧不变的第一帧），并看首个可见帧的墨迹贴着取样区的哪条边（入场面）。网页用画布像素精确比较；MP4 用解码帧找首个可见帧，并在网页到位帧的 ±mp4_settle_tol 帧窗口内找静止帧（与到位后第 3 帧的平均绝对差 ≤ mp4_static_mad）。判定脚本逐个元素输出这两个帧号（R9）。
- 达标条件：网页的首个可见帧与到位帧逐个等于 first_visible 与 settle；入场面正确（壶身与价格条从下边、标题从左边、卡片 / 规格 / 口号从右边进入）；MP4 的首个可见帧与网页相同，到位帧起连续静止、且窗口之前一帧仍在运动，是；否则否。
- 参数：`first_visible=bottle:1,title:10,card1:58,card2:79,card3:97,row1:199,row2:211,row3:223,row4:235,price:258,slogan:272; settle=bottle:30,title:39,card1:84,card2:105,card3:123,row1:210,row2:222,row3:234,row4:246,price:270,slogan:285; mp4_settle_tol=3; row_tol=2; mp4_row_tol=10; mp4_static_mad=1.5`
