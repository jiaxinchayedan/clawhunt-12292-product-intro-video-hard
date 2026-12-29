#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""03-reference/render.py —— 用 Pillow 按同一时间轴逐帧绘制，交给 imageio-ffmpeg 编码成 MP4。

用法（在 task/ 目录下）：

    python 03-reference/render.py                          # 写出 03-reference/out/product_intro.mp4
    python 03-reference/render.py --out FILE               # 换一个输出路径
    python 03-reference/render.py --frame 135 --png f.png  # 只导出第 135 帧的 PNG（调试用）

这是与网页 window.renderFrame(n) 各自独立的一套实现：读同一份时间轴数据（src/shot_data.js），
COPY 与 LAYOUT 两张表和 src/storyboard.js 里的同名表逐字相同（04-rubric/check.py 会核对），
但绘制代码全部用 Pillow 写。Pillow 的图形不带抗锯齿，所以先放大 2 倍画，再缩回 1280×720。
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
S = 2  # 超采样倍数

# COPY-BEGIN
COPY = {
  "brand": "溯壑",
  "product": "溯壑便携净水壶",
  "eyebrow": "溯壑 · 户外净水系列",
  "subtitle": "从溪流到壶口，全程净水",
  "slogan": "每一口，都有来处",
  "price_label": "到手价",
  "price": "¥269",
  "price_note": "溯壑便携净水壶",
  "shot_names": ["开场", "亮点", "净水", "规格", "价格"],
  "cards": [
    {"icon": "紫外灯", "title": "紫外杀菌", "desc": "UV-C 灯珠，每 4 分钟净水一轮"},
    {"icon": "膜管", "title": "超滤膜", "desc": "0.01 微米膜，泥沙虫卵拦在壶外"},
    {"icon": "指示灯", "title": "三色指示", "desc": "水质状态，三色灯一眼看清"}
  ]
}
# COPY-END

# LAYOUT-BEGIN
LAYOUT = {
  "bg": [
    ["#0A2B33", "#061A22"],
    ["#0B3140", "#071E2B"],
    ["#0C3A3A", "#08252A"],
    ["#10324A", "#0A1F31"],
    ["#0A2E38", "#061C25"]
  ],
  "colors": {
    "ink": "#EAF4F4",
    "muted": "#8FB6C2",
    "accent": "#3ECFB2",
    "amber": "#F4C95D",
    "card_fill": "#14404B",
    "card_line": "#2B6470",
    "icon_bg": "#0F333C",
    "bottle_fill": "#16424D",
    "bottle_line": "#7FD6CC",
    "water": "#2E9FB5",
    "water_top": "#8FE3F0",
    "dot_off": "#24505C",
    "dot_on": ["#F4C95D", "#6EE7A0", "#3ECFB2"]
  },
  "title": {"x": 64, "eyebrow_y": 72, "title_y": 126, "subtitle_y": 162, "eyebrow_size": 20, "title_size": 52, "subtitle_size": 24, "slide_px": 440},
  "bottle": {"cap": [226, 184, 354, 224, 12], "neck": [240, 224, 340, 258], "body": [196, 256, 384, 582, 34], "inner": [210, 270, 370, 568, 24], "water_top_full": 352, "lamp": [290, 204, 8], "dots": [[262, 300], [290, 300], [318, 300]], "dot_r": 7, "rise_px": 540},
  "cards": {"x": 640, "w": 560, "h": 128, "ys": [152, 302, 452], "r": 18, "icon_cx": 60, "icon_r": 34, "text_x": 116, "title_y": 56, "desc_y": 96, "title_size": 30, "desc_size": 20, "index_x": 532, "index_y": 44, "index_size": 18},
  "rows": {"x": 640, "w": 560, "h": 76, "ys": [150, 242, 334, 426], "bar": [0, 18, 6, 58], "key_x": 24, "value_x": 560, "text_y": 48, "key_size": 22, "value_size": 30, "divider_y": 75},
  "slogan": {"right_x": 1200, "y": 566, "size": 26},
  "price": {"box": [64, 606, 1216, 676, 20], "label_x": 96, "label_y": 44, "label_size": 22, "price_x": 176, "price_y": 49, "price_size": 40, "note_x": 1184, "note_y": 44, "note_size": 22, "rise_px": 130},
  "timeline": {"title_in_at": 0.3, "cards_in_at": [0.2, 0.9, 1.5], "cards_out_at": [0.0, 0.1, 0.2], "cards_out_s": 0.3, "dots_at": [0.5, 1.0, 1.5], "slogan_in_at": 0.5}
}
# LAYOUT-END

def rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


COLORS = {k: ([rgb(c) for c in v] if isinstance(v, list) else rgb(v)) for k, v in LAYOUT["colors"].items()}
TL = LAYOUT["timeline"]


def load_shot_data() -> dict:
    text = (HERE / "src" / "shot_data.js").read_text(encoding="utf-8")
    match = re.search(r"window\.SHOT_DATA\s*=\s*(\{.*\})\s*;\s*$", text, re.S)
    if not match:
        raise SystemExit("src/shot_data.js 里找不到 window.SHOT_DATA")
    return json.loads(match.group(1))


D = load_shot_data()
W, H, FPS, TOTAL = D["width"], D["height"], D["fps"], D["total_frames"]

FONT_FILES = {
    400: [
        "C:/Windows/Fonts/msyh.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "C:/Windows/Fonts/simhei.ttf",
    ],
    700: [
        "C:/Windows/Fonts/msyhbd.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "C:/Windows/Fonts/simhei.ttf",
    ],
}
_fonts: dict[tuple[int, int], ImageFont.FreeTypeFont] = {}


def get_font(weight: int, size: int) -> ImageFont.FreeTypeFont:
    key = (weight, size)
    if key not in _fonts:
        path = next((p for p in FONT_FILES[weight] if Path(p).exists()), None)
        if path is None:
            raise SystemExit(f"找不到可用的中文系统字体（字重 {weight}），请在 FONT_FILES 里补上本机字体路径")
        _fonts[key] = ImageFont.truetype(path, size)
    return _fonts[key]


def frame_of(seconds: float) -> int:
    """秒 → 帧号（与 storyboard.js 的 frameOf 相同）。"""
    return int(math.floor(seconds * FPS + 1e-9 + 0.5))


def progress(n: int, start_frame: int, dur_frames: int) -> float:
    return min(1.0, max(0.0, (n - start_frame) / dur_frames))


def ease(name: str, t: float) -> float:
    if name == "easeOutCirc":
        return math.sqrt(1 - (t - 1) ** 2)
    if name == "easeInOutQuint":
        return 16 * t ** 5 if t < 0.5 else 1 - (2 - 2 * t) ** 5 / 2
    if name == "easeInOutBack":
        c2 = 1.70158 * 1.525
        if t < 0.5:
            return (2 * t) ** 2 * ((c2 + 1) * 2 * t - c2) / 2
        return (2 * t - 2) ** 2 * ((c2 + 1) * (2 * t - 2) + c2) / 2 + 1
    if name == "easeInCubic":
        return t ** 3
    raise ValueError(f"未知缓动：{name}")


def shot_index_at(n: int) -> int:
    for i in range(len(D["shots"]) - 1, -1, -1):
        if n >= D["shots"][i]["start_frame"]:
            return i
    return 0


def P(v: float) -> int:
    """画布坐标 → 2 倍画布上的像素坐标。"""
    return int(round(v * S))


_backgrounds: dict[int, Image.Image] = {}


def background(shot_index: int) -> Image.Image:
    """每段镜头一条自上而下的线性渐变（整行同色）。"""
    if shot_index not in _backgrounds:
        top, bottom = (rgb(c) for c in LAYOUT["bg"][shot_index])
        height = H * S
        strip = Image.new("RGB", (1, height))
        for y in range(height):
            t = (y + 0.5) / height
            strip.putpixel((0, y), tuple(int(round(a + (b - a) * t)) for a, b in zip(top, bottom)))
        _backgrounds[shot_index] = strip.resize((W * S, height), Image.NEAREST)
    return _backgrounds[shot_index]


def _inner_mask() -> Image.Image:
    inner = LAYOUT["bottle"]["inner"]
    mask = Image.new("L", (W * S, H * S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [P(inner[0]), P(inner[1]), P(inner[2]) - 1, P(inner[3]) - 1], radius=P(inner[4]), fill=255
    )
    return mask


INNER_MASK = _inner_mask()


class Painter:
    """一帧的绘制上下文：图形直接画在 2 倍画布上，文字先记下来，最后在 2 倍画布上统一画。"""

    def __init__(self, n: int) -> None:
        self.n = n
        self.img = background(shot_index_at(n)).copy()
        self.d = ImageDraw.Draw(self.img)
        self.texts: list[tuple[str, float, float, int, int, tuple[int, int, int], str]] = []

    # ---- 基元（坐标都是 1280×720 画布坐标） ----

    def rr(self, x0, y0, x1, y1, r, fill, stroke, lw):
        if r > 0:
            self.d.rounded_rectangle([P(x0), P(y0), P(x1) - 1, P(y1) - 1], radius=P(r), fill=fill)
        else:
            self.d.rectangle([P(x0), P(y0), P(x1) - 1, P(y1) - 1], fill=fill)
        if stroke:
            h = lw / 2
            box = [P(x0 - h), P(y0 - h), P(x1) - 1 + P(h), P(y1) - 1 + P(h)]
            if r > 0:
                self.d.rounded_rectangle(box, radius=P(r + h), outline=stroke, width=int(round(lw * S)))
            else:
                self.d.rectangle(box, outline=stroke, width=int(round(lw * S)))

    def circle(self, cx, cy, r, fill, stroke, lw):
        if fill:
            self.d.ellipse([P(cx - r), P(cy - r), P(cx + r) - 1, P(cy + r) - 1], fill=fill)
        if stroke:
            h = lw / 2
            self.d.ellipse(
                [P(cx - r - h), P(cy - r - h), P(cx + r + h) - 1, P(cy + r + h) - 1],
                outline=stroke,
                width=int(round(lw * S)),
            )

    def line(self, x0, y0, x1, y1, color, lw):
        self.d.line([(P(x0), P(y0)), (P(x1), P(y1))], fill=color, width=int(round(lw * S)))
        h = lw / 2
        for x, y in ((x0, y0), (x1, y1)):
            self.d.ellipse([P(x - h), P(y - h), P(x + h) - 1, P(y + h) - 1], fill=color)

    def box(self, x0, y0, x1, y1, fill):
        self.d.rectangle([P(x0), P(y0), P(x1) - 1, P(y1) - 1], fill=fill)

    def text(self, s, x, y, size, weight, color, align):
        self.texts.append((s, x, y, size, weight, color, align))

    # ---- 三枚图标 ----

    def icon(self, i, cx, cy):
        accent = COLORS["accent"]
        if i == 0:
            self.rr(cx - 9, cy - 18, cx + 9, cy + 18, 9, None, accent, 3)
            for o in (-12, 0, 12):
                self.line(cx - 18, cy + o, cx - 27, cy + o, accent, 3)
                self.line(cx + 18, cy + o, cx + 27, cy + o, accent, 3)
        elif i == 1:
            self.rr(cx - 22, cy - 11, cx + 22, cy + 11, 11, None, accent, 3)
            for a, b in ((-8, -4), (-2, 2), (4, 8)):
                self.line(cx, cy + a, cx, cy + b, accent, 3)
            self.circle(cx - 13, cy - 4, 2.5, accent, None, 0)
            self.circle(cx - 9, cy + 4, 2.5, accent, None, 0)
            self.circle(cx + 12, cy, 2.5, accent, None, 0)
        else:
            self.rr(cx - 24, cy - 12, cx + 24, cy + 12, 12, None, accent, 3)
            for k in range(3):
                self.circle(cx - 12 + 12 * k, cy, 4.5, COLORS["dot_on"][k], None, 0)

    # ---- 各元素 ----

    def draw_bottle(self):
        n = self.n
        B, C = LAYOUT["bottle"], COLORS
        s1, s3 = D["shots"][0], D["shots"][2]
        e = ease(s1["ease_name"], progress(n, s1["start_frame"], frame_of(s1["enter_s"])))
        dy = (1 - e) * B["rise_px"]
        if dy >= B["rise_px"]:
            return
        neck, body, inner, cap = B["neck"], B["body"], B["inner"], B["cap"]
        self.rr(neck[0], neck[1] + dy, neck[2], neck[3] + dy, 0, C["bottle_fill"], C["bottle_line"], 3)
        self.rr(body[0], body[1] + dy, body[2], body[3] + dy, body[4], C["bottle_fill"], C["bottle_line"], 3)
        self.rr(inner[0], inner[1] + dy, inner[2], inner[3] + dy, inner[4], C["icon_bg"], C["dot_off"], 2)
        # 第 3 段镜头：水位按该段缓动上升
        ew = ease(s3["ease_name"], progress(n, s3["start_frame"], frame_of(s3["enter_s"])))
        top = inner[3] - ew * (inner[3] - B["water_top_full"])
        if inner[3] - top >= 1:
            region_box = (P(inner[0]), P(top), P(inner[2]), P(inner[3]))
            region = Image.new("RGB", (region_box[2] - region_box[0], region_box[3] - region_box[1]), C["water"])
            ImageDraw.Draw(region).rectangle([0, 0, region_box[2] - region_box[0] - 1, 3 * S - 1], fill=C["water_top"])
            self.img.paste(region, (region_box[0], region_box[1]), INNER_MASK.crop(region_box))
        # 三色指示灯：第 3 段镜头里依次点亮
        for k, (x, y) in enumerate(B["dots"]):
            on = n >= frame_of(s3["start_s"] + TL["dots_at"][k])
            self.circle(x, y + dy, B["dot_r"], C["dot_on"][k] if on else C["dot_off"], None, 0)
        self.rr(cap[0], cap[1] + dy, cap[2], cap[3] + dy, cap[4], C["icon_bg"], C["bottle_line"], 3)
        lamp_on = n >= s3["start_frame"]
        lamp = B["lamp"]
        self.circle(lamp[0], lamp[1] + dy, lamp[2], C["accent"] if lamp_on else C["dot_off"], None, 0)
        if lamp_on:
            self.circle(lamp[0], lamp[1] + dy, lamp[2] + 6, None, C["accent"], 2)

    def draw_title(self):
        T, C = LAYOUT["title"], COLORS
        s1 = D["shots"][0]
        e = ease(s1["ease_name"], progress(self.n, frame_of(s1["start_s"] + TL["title_in_at"]), frame_of(s1["enter_s"])))
        dx = -(1 - e) * T["slide_px"]
        if dx <= -T["slide_px"]:
            return
        self.text(COPY["eyebrow"], T["x"] + dx, T["eyebrow_y"], T["eyebrow_size"], 700, C["accent"], "left")
        self.text(COPY["product"], T["x"] + dx, T["title_y"], T["title_size"], 700, C["ink"], "left")
        self.text(COPY["subtitle"], T["x"] + dx, T["subtitle_y"], T["subtitle_size"], 400, C["muted"], "left")

    def draw_cards(self):
        n = self.n
        K, C = LAYOUT["cards"], COLORS
        s2, s4 = D["shots"][1], D["shots"][3]
        off = W - K["x"] + 4
        for i, y in enumerate(K["ys"]):
            pin = progress(n, frame_of(s2["start_s"] + TL["cards_in_at"][i]), frame_of(s2["enter_s"]))
            if pin <= 0:
                continue
            x = K["x"] + (1 - ease(s2["ease_name"], pin)) * off
            pout = progress(n, frame_of(s4["start_s"] + TL["cards_out_at"][i]), frame_of(TL["cards_out_s"]))
            if pout >= 1:
                continue
            x += ease("easeInCubic", pout) * off
            if x >= W:
                continue
            self.rr(x, y, x + K["w"], y + K["h"], K["r"], C["card_fill"], C["card_line"], 2)
            cx, cy = x + K["icon_cx"], y + K["h"] / 2
            self.circle(cx, cy, K["icon_r"], C["icon_bg"], C["accent"], 2)
            self.icon(i, cx, cy)
            self.text("0%d" % (i + 1), x + K["index_x"], y + K["index_y"], K["index_size"], 700, C["accent"], "right")
            self.text(COPY["cards"][i]["title"], x + K["text_x"], y + K["title_y"], K["title_size"], 700, C["ink"], "left")
            self.text(COPY["cards"][i]["desc"], x + K["text_x"], y + K["desc_y"], K["desc_size"], 400, C["muted"], "left")

    def draw_rows(self):
        n = self.n
        R, C = LAYOUT["rows"], COLORS
        s4 = D["shots"][3]
        off = W - R["x"] + 4
        for i, spec in enumerate(D["specs"]):
            p = progress(n, spec["reveal_frame"], frame_of(s4["enter_s"]))
            if p <= 0:
                continue
            x = R["x"] + (1 - ease(s4["ease_name"], p)) * off
            if x >= W:
                continue
            y = R["ys"][i]
            self.box(x + R["bar"][0], y + R["bar"][1], x + R["bar"][0] + R["bar"][2], y + R["bar"][1] + R["bar"][3], C["accent"])
            self.box(x, y + R["divider_y"], x + R["w"], y + R["divider_y"] + 2, C["card_line"])
            self.text(spec["spec_key"], x + R["key_x"], y + R["text_y"], R["key_size"], 400, C["muted"], "left")
            self.text(spec["spec_value"], x + R["value_x"], y + R["text_y"], R["value_size"], 700, C["ink"], "right")

    def draw_slogan(self):
        S, C = LAYOUT["slogan"], COLORS
        s5 = D["shots"][4]
        p = progress(self.n, frame_of(s5["start_s"] + TL["slogan_in_at"]), frame_of(s5["enter_s"]))
        if p <= 0:
            return
        width = get_font(700, S["size"]).getlength(COPY["slogan"])
        left = S["right_x"] - width
        x = S["right_x"] + (1 - ease(s5["ease_name"], p)) * (W - left + 4)
        if x - width >= W:
            return
        self.text(COPY["slogan"], x, S["y"], S["size"], 700, C["accent"], "right")

    def draw_price(self):
        P_, C = LAYOUT["price"], COLORS
        s5 = D["shots"][4]
        p = progress(self.n, s5["start_frame"], frame_of(s5["enter_s"]))
        if p <= 0:
            return
        y = P_["box"][1] + (1 - ease(s5["ease_name"], p)) * P_["rise_px"]
        if y >= H:
            return
        box = P_["box"]
        self.rr(box[0], y, box[2], y + (box[3] - box[1]), box[4], C["card_fill"], C["card_line"], 2)
        self.text(COPY["price_label"], P_["label_x"], y + P_["label_y"], P_["label_size"], 400, C["muted"], "left")
        self.text(COPY["price"], P_["price_x"], y + P_["price_y"], P_["price_size"], 700, C["amber"], "left")
        self.text(COPY["price_note"], P_["note_x"], y + P_["note_y"], P_["note_size"], 400, C["muted"], "right")


def render_frame(n: int) -> Image.Image:
    """按帧号确定地画出整帧（1280×720，RGB）。"""
    painter = Painter(n)
    painter.draw_bottle()
    painter.draw_title()
    painter.draw_rows()
    painter.draw_cards()
    painter.draw_slogan()
    painter.draw_price()
    # 文字也在 2 倍画布上画：超采样后的字形轮廓更接近浏览器画布的渲染结果
    for s, x, y, size, weight, color, align in painter.texts:
        anchor = "ls" if align == "left" else "rs"
        painter.d.text((x * S, y * S), s, font=get_font(weight, size * S), fill=color, anchor=anchor)
    return painter.img.reduce(S)


def encode(out_path: Path) -> None:
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-g", str(FPS), "-bf", "2",
        "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart", str(out_path),
    ]
    process = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for n in range(TOTAL):
            process.stdin.write(render_frame(n).tobytes())
    finally:
        process.stdin.close()
        code = process.wait()
    if code != 0:
        raise SystemExit(f"ffmpeg 退出码 {code}")


def main(argv: list[str] | None = None) -> int:
    # 任何控制台编码下都不因输出崩溃：统一按 UTF-8、LF 换行输出，编不出的字符用替代符
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", newline="\n")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="按分镜时间轴逐帧绘制并编码 MP4")
    parser.add_argument("--out", type=Path, default=HERE / "out" / "product_intro.mp4", help="输出 MP4 路径")
    parser.add_argument("--frame", type=int, default=None, help="只导出这一帧（配合 --png）")
    parser.add_argument("--png", type=Path, default=None, help="单帧 PNG 的输出路径")
    args = parser.parse_args(argv)

    if args.frame is not None:
        if args.png is None:
            parser.error("--frame 需要同时给 --png")
        args.png.parent.mkdir(parents=True, exist_ok=True)
        render_frame(args.frame).save(args.png)
        print(f"wrote {args.png.name}: frame {args.frame}")
        return 0

    encode(args.out)
    print(f"wrote {args.out.name}: {TOTAL} frames, {W}x{H}, {FPS} fps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
