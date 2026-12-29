# 溯壑便携净水壶 · 10 秒介绍动画（参考成品）

零构建、零外链的 Canvas 2D 动画页：五段镜头、三条卖点、规格逐行出现、结尾价格条收束。
品牌「溯壑」与产品均为虚构，画面全部由代码绘制，不含位图素材、配音配乐。

## 打开

- 双击 `03-reference/index.html`（file:// 即可，不需要服务器，也不需要联网）；
- 或在 `task/` 目录下运行 `python -m http.server 4173 --directory 03-reference`，再访问 `http://127.0.0.1:4173/`。

打开后自动播放一遍，停在第 299 帧。「播放」从当前帧继续（停在末帧时从头重播），「暂停」停住；拖动时间轴或点镜头段会跳到对应帧并暂停。

## 构建

没有构建步骤。`src/shot_data.js` 由 `tools/build_shots.py` 从 `02-inputs/*.csv` 生成：

    python tools/build_shots.py            # 两份 CSV → src/shot_data.js
    python tools/build_shots.py --seed     # 先把脚本内置的自拟表写成两份 CSV，再生成 src/shot_data.js

脚本里没有随机量，每次运行的结果逐字节相同。

## 导出

    python 03-reference/render.py          # 写出 03-reference/out/product_intro.mp4

依赖 Python 3、Pillow、imageio-ffmpeg（`pip install pillow imageio-ffmpeg`）。`render.py` 与网页是两套独立实现，读同一份时间轴数据 `src/shot_data.js`；两份实现里的文案表 COPY 与版式表 LAYOUT 逐字相同。

## 判定

    python 04-rubric/check.py

依赖 Pillow、Playwright（`pip install playwright && playwright install chromium`）、ffprobe，以及 ffmpeg（imageio-ffmpeg 自带）。脚本逐条输出结构检查与判据的 pass/fail 和实测值；全部通过时退出码 0，有不通过时 1，缺环境依赖时 2。

网页与成片的抽帧比对（Q3）只比对非文字块：文字字形随系统字体变化，成片是用导出机器的字体画的，本机浏览器字体不同（例如 macOS 的 PingFang SC、Linux 的 Noto Sans CJK SC）时文字块必然有差异，所以不参与比对。文案内容与位置由结构检查 S-09 守住。

## 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 页面：画布、播放 / 暂停、时间轴、镜头段 |
| `src/storyboard.js` | 分镜绘制与播放器；`window.renderFrame(n)` 入口；文案表 COPY 与版式表 LAYOUT |
| `src/shot_data.js` | 时间轴数据（生成文件，勿手改） |
| `render.py` | Pillow 逐帧绘制，交给 imageio-ffmpeg 编码 |
| `out/product_intro.mp4` | 成片：10 秒、1280×720、30 fps、300 帧 |

成片第 0 帧按 R7 是纯背景（没有元素入场），所以封面是空白渐变，从第 1 帧起看。

## 时间轴

| 帧 | 镜头 | 发生什么 |
|---|---|---|
| 0 | S1 开场 | 纯背景 |
| 1–30 | S1 | 壶身从下方升入，1.0 秒到位 |
| 10–39 | S1 | 标题区从左侧滑入，1.3 秒到位 |
| 51 | S2 亮点 | 底色切换 |
| 58–84 | S2 | 卡片 1 从右侧滑入 |
| 79–105 | S2 | 卡片 2 从右侧滑入 |
| 97–123 | S2 | 卡片 3 从右侧滑入 |
| 129 | S3 净水 | 底色切换；紫外灯亮，水位开始上升，5.8 秒到位 |
| 144 / 159 / 174 | S3 | 三色指示灯依次点亮 |
| 183 | S4 规格 | 底色切换；三张卡片依次向右滑出，第 198 帧清空 |
| 199–210 | S4 | 规格 1 滑入 |
| 211–222 | S4 | 规格 2 滑入 |
| 223–234 | S4 | 规格 3 滑入 |
| 235–246 | S4 | 规格 4 滑入 |
| 249 | S5 价格 | 底色切换；价格条从下方升入，9.0 秒到位 |
| 272–285 | S5 | 口号从右侧滑入 |
| 285–299 | S5 | 画面定格 |
