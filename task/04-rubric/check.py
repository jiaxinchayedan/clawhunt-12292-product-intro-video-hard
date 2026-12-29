#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""04-rubric/check.py —— 「溯壑便携净水壶 10 秒介绍动画」逐条判据自动判定。

用法（在仓库根目录下，或在 task/ 目录下）：

    python task/04-rubric/check.py
    python 04-rubric/check.py

先输出「结构」检查，再输出「判据」检查（视觉 4 / 功能 6 / 定量 4），每条一行 PASS/FAIL 与实测值。
全部通过时退出码 0；有 FAIL 时 1；缺 Playwright、ffprobe、ffmpeg 或 Pillow 时 2（写明原因，不假装通过）。
输出里只出现相对仓库根目录的路径，所以同一份仓库放在任意位置跑出来的输出逐字节相同。
判据的阈值与期望值全部读自 04-rubric/rubric.md 的「参数」行。
"""
from __future__ import annotations

import base64
import csv
import io
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    from PIL import Image, ImageChops, ImageStat
except ImportError as exc:  # pragma: no cover - 环境缺失路径
    print(f"环境缺失：需要 Pillow（pip install pillow）。原因：{exc}")
    sys.exit(2)

# 判定输出是证据：不管控制台编码是什么（cp1252 / GBK / UTF-8），都按 UTF-8、LF 换行输出，不会因编码崩溃
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace", newline="\n")
    except Exception:
        pass

TASK = Path(__file__).resolve().parents[1]
REPO = TASK.parent
REF = TASK / "03-reference"
MP4 = REF / "out" / "product_intro.mp4"
W, H = 1280, 720
TOTAL = 300

REQUIRED_DIRS = ["01-brief", "02-inputs", "03-reference", "04-rubric", "05-licenses", "tools"]
REQUIRED_FILES = [
    "01-brief/需求原文.md",
    "02-inputs/shotlist.csv",
    "02-inputs/specs.csv",
    "03-reference/index.html",
    "03-reference/src/storyboard.js",
    "03-reference/src/shot_data.js",
    "03-reference/render.py",
    "03-reference/README.md",
    "03-reference/out/product_intro.mp4",
    "04-rubric/rubric.md",
    "04-rubric/check.py",
    "05-licenses/来源与授权.md",
    "tools/build_shots.py",
]
GROUP_COUNTS = {"视觉": 4, "功能": 6, "定量": 4}
LICENSE_SENTENCE = "本单样本许可：授权委托方将本仓库的全部内容用于 AI 模型训练与评测，允许改写加工；样本仅供委托方评测与训练，不转售、不再分发。"
SELF_MADE_SENTENCE = "需求原文是自拟委托，不是真实委托脱敏"
TOPIC_TERMS = ["产品介绍", "Visual Coding 代码生成视频", "困难"]

JUNK_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
JUNK_SUFFIXES = (".pyc", ".pyo", ".bak", ".swp", ".swo", ".tmp", ".orig", ".rej")

# 各元素的取样区（画布坐标 [x0, y0, x1, y1]）。左边界一列始终是背景，用来判断「整行同色」。
REGIONS = {
    "bottle": (180, 180, 400, 720),
    "title": (0, 40, 600, 175),
    "card1": (630, 142, 1280, 290),
    "card2": (630, 292, 1280, 440),
    "card3": (630, 442, 1280, 590),
    "row1": (630, 149, 1280, 227),
    "row2": (630, 241, 1280, 319),
    "row3": (630, 333, 1280, 411),
    "row4": (630, 425, 1280, 503),
    "price": (410, 598, 1226, 720),
    "slogan": (880, 535, 1280, 580),
}
SCAN_FROM_START = ["bottle", "title", "card1", "card2", "card3", "price"]
SCAN_AFTER_CARDS = ["row1", "row2", "row3", "row4", "slogan"]
CARD_NAMES = ["card1", "card2", "card3"]
CARDS_EXIT_FROM = 183
ENTER_EDGE = {
    "bottle": "bottom",
    "title": "left",
    "card1": "right",
    "card2": "right",
    "card3": "right",
    "row1": "right",
    "row2": "right",
    "row3": "right",
    "row4": "right",
    "price": "bottom",
    "slogan": "right",
}
PATCHES = [(1000, 8, 1270, 36), (10, 8, 60, 36)]
V2_ZONES = {
    "title": (0, 40, 600, 175),
    "card1": (630, 142, 1210, 290),
    "card2": (630, 292, 1210, 440),
    "card3": (630, 442, 1210, 590),
}
V4_ZONES = {
    "标题区": (0, 40, 600, 175),
    "卡片1标题": (752, 176, 1060, 218),
    "卡片1说明": (752, 226, 1120, 258),
    "卡片2标题": (752, 326, 1060, 368),
    "卡片2说明": (752, 376, 1120, 408),
    "卡片3标题": (752, 476, 1060, 518),
    "卡片3说明": (752, 526, 1120, 558),
}
PRICE_BOX = (64, 606, 1216, 676)
AMBER = (244, 201, 93)

FAKE_CLOCK_JS = """
(() => {
  let now = 1000;
  performance.now = () => now;
  window.__advance = (ms) => { now += ms; return now; };
})()
"""

GEOMETRY_JS = """
() => {
  const de = document.documentElement;
  const r = (el) => { const b = el.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
  const cv = document.getElementById('screen');
  return {
    scrollWidth: de.scrollWidth, clientWidth: de.clientWidth,
    innerWidth: window.innerWidth, innerHeight: window.innerHeight,
    canvasAttr: [cv.width, cv.height],
    canvas: r(cv), controls: r(document.getElementById('controls')),
    buttons: ['btn-play', 'btn-pause', 'timeline', 'shots'].map((id) => r(document.getElementById(id)))
  };
}
"""

SMALL_PROBE_JS = """
(args) => {
  const cv = document.getElementById('screen');
  const ctx = cv.getContext('2d');
  const out = { hasRenderFrame: typeof window.renderFrame === 'function', attr: [cv.width, cv.height], ink: {} };
  if (!out.hasRenderFrame) { return out; }
  const shot = (n) => { window.renderFrame(n); return cv.toDataURL('image/png'); };
  const a = shot(args.detFrame), b = shot(20), c = shot(args.detFrame);
  out.sameTwice = a === c;
  for (const n of args.sampleFrames) {
    window.renderFrame(n);
    const d = ctx.getImageData(0, 0, args.width, args.height).data;
    let count = 0;
    for (let y = 0; y < args.height; y++) {
      const base = y * args.width * 4;
      const r = d[base], g = d[base + 1], bl = d[base + 2];
      for (let x = 1; x < args.width; x++) {
        const i = (y * args.width + x) * 4;
        if (Math.abs(d[i] - r) > args.inkTol || Math.abs(d[i + 1] - g) > args.inkTol || Math.abs(d[i + 2] - bl) > args.inkTol) { count++; }
      }
    }
    out.ink[n] = count;
  }
  return out;
}
"""

PROBE_JS = r"""
(args) => {
  const W = args.width, H = args.height, TOTAL = args.total;
  const cv = document.getElementById('screen');
  const ctx = cv.getContext('2d');
  const regions = args.regions;
  const names = Object.keys(regions);
  const st = {};
  for (const name of names) {
    st[name] = { seen: -1, settle: -1, p1: null, p2: null, scanFrom: args.scanFromStart.indexOf(name) >= 0 ? 0 : -1 };
  }
  const patchSeries = args.patches.map(() => []);
  const png = {};
  const inkCounts = {};
  const firstBox = {};
  const textBoxes = {};
  const out = { framesRendered: 0, frame0RowDev: -1, v2: null, v3: null, v4: null };
  let cardsCleared = -1;
  let lastData = null;

  const uniform = (data, box, tol) => {
    const x0 = box[0], y0 = box[1], x1 = box[2], y1 = box[3];
    for (let y = y0; y < y1; y++) {
      const base = (y * W + x0) * 4;
      const r = data[base], g = data[base + 1], b = data[base + 2];
      for (let x = x0 + 1; x < x1; x++) {
        const i = (y * W + x) * 4;
        if (Math.abs(data[i] - r) > tol || Math.abs(data[i + 1] - g) > tol || Math.abs(data[i + 2] - b) > tol) { return false; }
      }
    }
    return true;
  };
  const crop = (data, box) => {
    const x0 = box[0], y0 = box[1], x1 = box[2], y1 = box[3];
    const buf = new Uint8ClampedArray((x1 - x0) * (y1 - y0) * 3);
    let k = 0;
    for (let y = y0; y < y1; y++) {
      for (let x = x0; x < x1; x++) {
        const i = (y * W + x) * 4;
        buf[k++] = data[i]; buf[k++] = data[i + 1]; buf[k++] = data[i + 2];
      }
    }
    return buf;
  };
  const same = (a, b) => {
    if (!a || !b || a.length !== b.length) { return false; }
    for (let i = 0; i < a.length; i++) { if (a[i] !== b[i]) { return false; } }
    return true;
  };
  const inkBox = (data, box, tol) => {
    const x0 = box[0], y0 = box[1], x1 = box[2], y1 = box[3];
    let minX = 1e9, minY = 1e9, maxX = -1, maxY = -1, count = 0;
    for (let y = y0; y < y1; y++) {
      const base = (y * W + x0) * 4;
      const r = data[base], g = data[base + 1], b = data[base + 2];
      for (let x = x0 + 1; x < x1; x++) {
        const i = (y * W + x) * 4;
        if (Math.abs(data[i] - r) > tol || Math.abs(data[i + 1] - g) > tol || Math.abs(data[i + 2] - b) > tol) {
          count++;
          if (x < minX) { minX = x; }
          if (x > maxX) { maxX = x; }
          if (y < minY) { minY = y; }
          if (y > maxY) { maxY = y; }
        }
      }
    }
    return count ? { box: [minX, minY, maxX + 1, maxY + 1], count } : { box: null, count: 0 };
  };
  const lum = (r, g, b) => {
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const contrast = (data, box) => {
    const x0 = box[0], y0 = box[1], x1 = box[2], y1 = box[3];
    const vals = [];
    for (let y = y0; y < y1; y++) {
      for (let x = x0; x < x1; x++) {
        const i = (y * W + x) * 4;
        vals.push(lum(data[i], data[i + 1], data[i + 2]));
      }
    }
    vals.sort((a, b) => a - b);
    const lo = vals[Math.floor(vals.length * 0.5)];
    const hi = vals[Math.min(vals.length - 1, Math.floor(vals.length * 0.999))];
    return (hi + 0.05) / (lo + 0.05);
  };
  const countNear = (data, box, rgb, tol) => {
    let count = 0;
    for (let y = box[1]; y < box[3]; y++) {
      for (let x = box[0]; x < box[2]; x++) {
        const i = (y * W + x) * 4;
        if (Math.abs(data[i] - rgb[0]) <= tol && Math.abs(data[i + 1] - rgb[1]) <= tol && Math.abs(data[i + 2] - rgb[2]) <= tol) { count++; }
      }
    }
    return count;
  };
  const inkBoxAgainst = (data, ref, box, tol) => {
    const x0 = box[0], y0 = box[1], x1 = box[2], y1 = box[3];
    let minX = 1e9, minY = 1e9, maxX = -1, maxY = -1, count = 0;
    for (let y = y0; y < y1; y++) {
      for (let x = x0; x < x1; x++) {
        const i = (y * W + x) * 4;
        if (Math.abs(data[i] - ref[i]) > tol || Math.abs(data[i + 1] - ref[i + 1]) > tol || Math.abs(data[i + 2] - ref[i + 2]) > tol) {
          count++;
          if (x < minX) { minX = x; }
          if (x > maxX) { maxX = x; }
          if (y < minY) { minY = y; }
          if (y > maxY) { maxY = y; }
        }
      }
    }
    return count ? { box: [minX, minY, maxX + 1, maxY + 1], count } : { box: null, count: 0 };
  };
  const rowDev = (data) => {
    let worst = 0;
    for (let y = 0; y < H; y++) {
      let lo0 = 255, hi0 = 0, lo1 = 255, hi1 = 0, lo2 = 255, hi2 = 0;
      for (let x = 0; x < W; x++) {
        const i = (y * W + x) * 4;
        const r = data[i], g = data[i + 1], b = data[i + 2];
        if (r < lo0) { lo0 = r; } if (r > hi0) { hi0 = r; }
        if (g < lo1) { lo1 = g; } if (g > hi1) { hi1 = g; }
        if (b < lo2) { lo2 = b; } if (b > hi2) { hi2 = b; }
      }
      worst = Math.max(worst, hi0 - lo0, hi1 - lo1, hi2 - lo2);
    }
    return worst;
  };
  const inkCount = (data, tol) => {
    let count = 0;
    for (let y = 0; y < H; y++) {
      const base = y * W * 4;
      const r = data[base], g = data[base + 1], b = data[base + 2];
      for (let x = 1; x < W; x++) {
        const i = (y * W + x) * 4;
        if (Math.abs(data[i] - r) > tol || Math.abs(data[i + 1] - g) > tol || Math.abs(data[i + 2] - b) > tol) { count++; }
      }
    }
    return count;
  };

  for (let n = 0; n < TOTAL; n++) {
    window.renderFrame(n);
    out.framesRendered++;
    const data = ctx.getImageData(0, 0, W, H).data;
    const prevData = n > 0 ? lastData : data;
    lastData = data;
    if (n === 0) { out.frame0RowDev = rowDev(data); }
    if (args.sampleFrames.indexOf(n) >= 0) { inkCounts[n] = inkCount(data, args.inkTol); }
    if (args.pngFrames.indexOf(n) >= 0) {
      png[n] = cv.toDataURL('image/png');
      textBoxes[n] = window.Storyboard.textBoxes();
    }
    args.patches.forEach((p, i) => {
      let s0 = 0, s1 = 0, s2 = 0;
      for (let y = p[1]; y < p[3]; y++) {
        for (let x = p[0]; x < p[2]; x++) {
          const k = (y * W + x) * 4;
          s0 += data[k]; s1 += data[k + 1]; s2 += data[k + 2];
        }
      }
      const area = (p[2] - p[0]) * (p[3] - p[1]);
      patchSeries[i].push([s0 / area, s1 / area, s2 / area]);
    });
    if (cardsCleared < 0 && n >= args.cardsExitFrom && args.cardNames.every((nm) => uniform(data, regions[nm], args.rowTol))) {
      cardsCleared = n;
      for (const nm of args.scanAfterCards) { st[nm].scanFrom = n; }
    }
    for (const name of names) {
      const s = st[name];
      if (s.seen < 0) {
        if (s.scanFrom >= 0 && n >= s.scanFrom && !uniform(data, regions[name], args.rowTol)) {
          s.seen = n;
          s.p1 = crop(data, regions[name]);
          s.p2 = null;
          firstBox[name] = inkBoxAgainst(data, prevData, regions[name], args.inkTol).box;
        }
      } else if (s.settle < 0) {
        const cur = crop(data, regions[name]);
        if (s.p2 && same(cur, s.p1) && same(cur, s.p2)) {
          s.settle = n - 2;
          s.p1 = null;
          s.p2 = null;
        } else {
          s.p2 = s.p1;
          s.p1 = cur;
        }
      }
    }
    if (n === args.v2Frame) {
      out.v2 = {};
      for (const k of Object.keys(args.v2Zones)) { out.v2[k] = inkBox(data, args.v2Zones[k], args.v2InkTol); }
      out.v4 = {};
      for (const k of Object.keys(args.v4Zones)) { out.v4[k] = contrast(data, args.v4Zones[k]); }
    }
    if (n === args.v3Frame) {
      out.v3 = { amber: countNear(data, args.priceBox, args.amber, args.amberTol), ink: inkBox(data, [0, 0, W, H], args.v3InkTol) };
    }
  }

  const shot = (n) => { window.renderFrame(n); return cv.toDataURL('image/png'); };
  const readout = () => document.getElementById('readout').textContent;
  const d1 = shot(args.detFrame), d2 = shot(20), d3 = shot(args.detFrame);
  const fNeg = shot(-5);
  out.readoutNeg = readout();
  const f300 = shot(300);
  out.readoutOver = readout();
  const f0 = shot(0), f299 = shot(299), f298 = shot(298);
  out.readoutLast = readout();
  out.sameTwice = d1 === d3;
  out.clampLow = fNeg === f0;
  out.clampHigh = f300 === f299;
  out.endStatic = f298 === f299;
  out.firstNeLast = f0 !== f299;
  out.cardsCleared = cardsCleared;
  out.seen = {};
  out.settle = {};
  for (const name of names) { out.seen[name] = st[name].seen; out.settle[name] = st[name].settle; }
  out.firstBox = firstBox;
  out.patchSeries = patchSeries;
  out.inkCounts = inkCounts;
  out.png = png;
  out.textBoxes = textBoxes;
  out.attr = [cv.width, cv.height];
  return out;
}
"""


# --------------------------------------------------------------------------- 工具


def rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_params(body: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in body.strip().strip("`").split(";"):
        part = part.strip()
        if not part:
            continue
        key, sep, value = part.partition("=")
        if not sep:
            raise ValueError(f"参数行里有不成对的片段：{part!r}")
        out[key.strip()] = value.strip()
    return out


def p_int(params: dict[str, str], key: str) -> int:
    return int(params[key])


def p_float(params: dict[str, str], key: str) -> float:
    return float(params[key])


def p_list(params: dict[str, str], key: str) -> list[str]:
    return [v.strip() for v in params[key].split(",") if v.strip()]


def p_int_list(params: dict[str, str], key: str) -> list[int]:
    return [int(v) for v in p_list(params, key)]


def p_map(params: dict[str, str], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for item in p_list(params, key):
        name, sep, value = item.partition(":")
        if not sep:
            raise ValueError(f"参数 {key} 里的 {item!r} 不是「名字:帧号」")
        out[name.strip()] = int(value)
    return out


def parse_rubric() -> tuple[dict[str, dict], dict[str, int]]:
    text = read_text(TASK / "04-rubric" / "rubric.md")
    items: dict[str, dict] = {}
    group_counts: dict[str, int] = {}
    group = None
    current = None
    for line in text.splitlines():
        m = re.match(r"^## (视觉|功能|定量)（(\d+) 条）\s*$", line)
        if m:
            group = m.group(1)
            group_counts[group] = int(m.group(2))
            current = None
            continue
        m = re.match(r"^### ([VFQ]\d+) (.+?)（((?:R\d+、?)+)）\s*$", line)
        if m and group:
            cid = m.group(1)
            current = {
                "id": cid,
                "group": group,
                "title": m.group(2),
                "r": re.findall(r"R\d", m.group(3)),
                "method": "",
                "condition": "",
                "params": {},
            }
            items[cid] = current
            continue
        if current is not None:
            for key, field in (("判定办法", "method"), ("达标条件", "condition"), ("参数", "params")):
                prefix = f"- {key}："
                if line.startswith(prefix):
                    body = line[len(prefix):].strip()
                    if field == "params":
                        current["params"] = parse_params(body)
                    else:
                        current[field] = body
    return items, group_counts


def is_junk(path: Path) -> bool:
    parts = path.relative_to(TASK).parts
    if any(part == "__pycache__" or part.startswith(".") for part in parts[:-1]):
        return True
    name = path.name
    if name in JUNK_NAMES or name.startswith(".") or name.endswith("~"):
        return True
    return name.endswith(JUNK_SUFFIXES)


def listed_files() -> list[str]:
    out: list[str] = []
    for folder in ("02-inputs", "03-reference"):
        for path in sorted((TASK / folder).rglob("*")):
            if path.is_file() and not is_junk(path):
                out.append(path.relative_to(TASK).as_posix())
    return out


def extract_block(text: str, name: str, kind: str) -> dict:
    if kind == "js":
        pattern = rf"/\*{name}-BEGIN\*/\s*var {name} = (\{{.*?\}});\s*/\*{name}-END\*/"
    else:
        pattern = rf"# {name}-BEGIN\n{name} = (\{{.*?\}})\n# {name}-END"
    m = re.search(pattern, text, re.S)
    if not m:
        raise ValueError(f"找不到 {kind} 的 {name} 表")
    return json.loads(m.group(1))


def box_gap(a: list[int], b: list[int]) -> int:
    """两个轴对齐包围盒 [x0, y0, x1, y1] 的间距：分离时为正，重叠时为负。"""
    gx = max(b[0] - a[2], a[0] - b[2])
    gy = max(b[1] - a[3], a[1] - b[3])
    return max(gx, gy)


def enters_from(box: list[int] | None, region: tuple[int, int, int, int], edge: str) -> bool:
    """首个可见帧的墨迹是否贴着取样区的入场面，并且只占靠入场面那一半。"""
    if not box:
        return False
    mid_x = (region[0] + region[2]) / 2
    mid_y = (region[1] + region[3]) / 2
    if edge == "right":
        return box[2] == region[2] and box[0] > mid_x
    if edge == "left":
        return box[0] <= region[0] + 8 and box[2] < mid_x
    return box[3] == region[3] and box[1] > mid_y


def row_deviation(img: Image.Image, box: tuple[int, int, int, int]) -> int:
    crop = img.crop(box)
    w, h = crop.size
    ref = crop.crop((0, 0, 1, h)).resize((w, h), Image.NEAREST)
    return max(hi for _lo, hi in ImageChops.difference(crop, ref).getextrema())


def region_mad(a: Image.Image, b: Image.Image) -> float:
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3


def jump_frames(series: list[list[float]], threshold: float) -> list[int]:
    out: list[int] = []
    for n in range(1, len(series)):
        if max(abs(a - b) for a, b in zip(series[n], series[n - 1])) > threshold:
            out.append(n)
    return out


class Report:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str, bool, str]] = []

    def add(self, section: str, cid: str, title: str, ok: bool, measured: str) -> None:
        self.rows.append((section, cid, title, bool(ok), measured))

    def dump(self, skip_structure: bool = False) -> None:
        for section, cid, title, ok, measured in self.rows:
            if skip_structure and section == "结构":
                continue
            print(f"{'PASS' if ok else 'FAIL'}  [{section}] {cid:<5} {title}｜实测：{measured}")


class Ctx:
    """各条判据共用的上下文。"""

    def __init__(self, rubric: dict[str, dict]) -> None:
        self.rubric = rubric
        self.brief = ""
        self.shot_rows: list[list[str]] = []
        self.spec_rows: list[list[str]] = []
        self.rebuild: dict[str, bool] = {}
        self.file_page = None
        self.http_page = None
        self.file_log: dict[str, list] = {}
        self.http_log: dict[str, list] = {}
        self.probe: dict = {}
        self.mp4: dict = {}
        self.ffprobe: dict = {}
        self.ffprobe_path = ""
        self.ffmpeg_path = ""

    def params(self, cid: str) -> dict[str, str]:
        return self.rubric[cid]["params"]


# --------------------------------------------------------------------------- 结构检查


def s01_files() -> tuple[bool, str]:
    missing_dirs = [d for d in REQUIRED_DIRS if not (TASK / d).is_dir()]
    missing_files = [p for p in REQUIRED_FILES if not (TASK / p).is_file()]
    ok = not missing_dirs and not missing_files
    measured = (
        f"目录 {len(REQUIRED_DIRS) - len(missing_dirs)}/{len(REQUIRED_DIRS)}，"
        f"点名文件 {len(REQUIRED_FILES) - len(missing_files)}/{len(REQUIRED_FILES)}"
    )
    if not ok:
        measured += f"；缺 {missing_dirs + missing_files}"
    return ok, measured


def s02_csv(C: Ctx) -> tuple[bool, str]:
    with (TASK / "02-inputs" / "shotlist.csv").open(encoding="utf-8", newline="") as handle:
        C.shot_rows = [row for row in csv.reader(handle) if row]
    with (TASK / "02-inputs" / "specs.csv").open(encoding="utf-8", newline="") as handle:
        C.spec_rows = [row for row in csv.reader(handle) if row]
    shot_header_ok = C.shot_rows[0] == ["shot_id", "start_s", "end_s", "easing"]
    spec_header_ok = C.spec_rows[0] == ["spec_key", "spec_value", "reveal_s"]
    contiguous = all(
        abs(float(C.shot_rows[i][2]) - float(C.shot_rows[i + 1][1])) < 1e-9
        for i in range(1, len(C.shot_rows) - 1)
    )
    # rubric 里写死的期望帧号必须等于 shotlist.csv 的 round(start_s × 30)
    starts = [int(round(float(row[1]) * 30)) for row in C.shot_rows[1:]]
    want_cut = ",".join(str(s) for s in starts[1:])
    want_start = ",".join(str(s) for s in starts)
    cut_bound = C.params("Q2").get("cut_frames") == want_cut
    start_bound = C.params("F4").get("start_frames") == want_start
    ok = shot_header_ok and spec_header_ok and contiguous and cut_bound and start_bound
    return ok, (
        f"shotlist.csv 表头 {'相符' if shot_header_ok else '不符'}（{len(C.shot_rows) - 1} 行，首尾相接 {'是' if contiguous else '否'}）；"
        f"specs.csv 表头 {'相符' if spec_header_ok else '不符'}（{len(C.spec_rows) - 1} 行）；"
        f"rubric 的 cut_frames = start_s×30 {'是' if cut_bound else '否'}（{want_cut}），"
        f"start_frames = start_s×30 {'是' if start_bound else '否'}（{want_start}）"
    )


def s03_requirements(C: Ctx) -> tuple[bool, str]:
    found = [k for k in range(1, 10) if re.search(rf"^### R{k}\b", C.brief, re.M)]
    covered = sorted({r for item in C.rubric.values() for r in item["r"]}, key=lambda s: int(s[1:]))
    no_ref = [cid for cid, item in C.rubric.items() if not item["r"]]
    ok = len(found) == 9 and covered == [f"R{k}" for k in range(1, 10)] and not no_ref
    return ok, (
        f"需求原文 R 编号 {len(found)}/9；rubric 覆盖 {len(covered)}/9；"
        f"无 R 引用的判据 {len(no_ref)} 条"
    )


def s04_rubric_shape(C: Ctx, group_counts: dict[str, int]) -> tuple[bool, str]:
    counts = {g: sum(1 for item in C.rubric.values() if item["group"] == g) for g in GROUP_COUNTS}
    counts_ok = all(counts[g] == GROUP_COUNTS[g] == group_counts.get(g) for g in GROUP_COUNTS)
    incomplete = [cid for cid, item in C.rubric.items() if not (item["method"] and item["condition"] and item["params"])]
    no_assert = [cid for cid in C.rubric if cid not in CRITERIA]
    extra = [cid for cid in CRITERIA if cid not in C.rubric]
    ok = counts_ok and not incomplete and not no_assert and not extra
    return ok, (
        f"条数 视觉 {counts['视觉']} / 功能 {counts['功能']} / 定量 {counts['定量']}；"
        f"缺三段文字的 {len(incomplete)} 条；无断言的 {len(no_assert)} 条；脚本里多出的 {len(extra)} 条"
    )


def s05_licenses() -> tuple[bool, str]:
    text = read_text(TASK / "05-licenses" / "来源与授权.md")
    files = listed_files()
    missing = [f for f in files if f not in text]
    has_license = LICENSE_SENTENCE in text
    has_self_made = SELF_MADE_SENTENCE in text
    ok = not missing and has_license and has_self_made
    return ok, (
        f"02-inputs/ 与 03-reference/ 下 {len(files)} 个文件，缺列 {len(missing)} 个；"
        f"授权句 {'有' if has_license else '无'}；自拟委托句 {'有' if has_self_made else '无'}"
        + (f"；缺 {missing}" if missing else "")
    )


def s06_topic(C: Ctx) -> tuple[bool, str]:
    html = read_text(REF / "index.html")
    m = re.search(r"<title>(.*?)</title>", html, re.S)
    title = m.group(1) if m else ""
    m = re.search(r'<p id="topic">(.*?)</p>', html, re.S)
    visible = m.group(1) if m else ""
    m = re.search(r"## 选题\s*\n(.+?)(?:\n\n|\n#)", C.brief, re.S)
    topic = m.group(1) if m else ""
    in_brief = [t for t in TOPIC_TERMS if t in topic]
    in_title = [t for t in TOPIC_TERMS if t in title]
    in_visible = [t for t in TOPIC_TERMS if t in visible]
    ok = len(in_brief) == 3 and len(in_title) == 3 and len(in_visible) == 3
    return ok, (
        f"需求原文选题段 {len(in_brief)}/3，页面 <title> {len(in_title)}/3，页面题头 {len(in_visible)}/3"
        f"（{'、'.join(TOPIC_TERMS)}）"
    )


def s07_no_external() -> tuple[bool, str]:
    hits: list[str] = []
    for name in ("index.html", "src/storyboard.js", "src/shot_data.js"):
        text = read_text(REF / name)
        for m in re.finditer(r"(?:https?:)?//[A-Za-z0-9.-]+\.[a-z]{2,}", text):
            hits.append(f"{name}:{m.group(0)}")
    html = read_text(REF / "index.html")
    has_icon = '<link rel="icon" href="data:,">' in html
    ok = not hits and has_icon
    return ok, f"外链 {len(hits)} 处；favicon 空图标 {'有' if has_icon else '无'}" + (f"；{hits}" if hits else "")


def s08_rebuild(C: Ctx) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        proc = subprocess.run(
            [
                sys.executable,
                str(TASK / "tools" / "build_shots.py"),
                "--seed",
                "--inputs",
                str(tmp_path / "inputs"),
                "--out",
                str(tmp_path / "shot_data.js"),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        if proc.returncode != 0:
            return False, f"build_shots.py 退出码 {proc.returncode}：{proc.stderr.strip()[:200]}"
        pairs = {
            "shotlist.csv": (tmp_path / "inputs" / "shotlist.csv", TASK / "02-inputs" / "shotlist.csv"),
            "specs.csv": (tmp_path / "inputs" / "specs.csv", TASK / "02-inputs" / "specs.csv"),
            "shot_data.js": (tmp_path / "shot_data.js", REF / "src" / "shot_data.js"),
        }
        C.rebuild = {name: a.read_bytes() == b.read_bytes() for name, (a, b) in pairs.items()}
    ok = all(C.rebuild.values())
    return ok, "、".join(f"{name} {'一致' if same else '不一致'}" for name, same in C.rebuild.items())


def s09_tables(C: Ctx) -> tuple[bool, str]:
    js = read_text(REF / "src" / "storyboard.js")
    py = read_text(REF / "render.py")
    try:
        copy_js, copy_py = extract_block(js, "COPY", "js"), extract_block(py, "COPY", "py")
        layout_js, layout_py = extract_block(js, "LAYOUT", "js"), extract_block(py, "LAYOUT", "py")
    except (ValueError, json.JSONDecodeError) as exc:
        return False, f"表解析失败：{exc}"
    copy_same = copy_js == copy_py
    layout_same = layout_js == layout_py
    strings = [copy_js[k] for k in ("product", "eyebrow", "subtitle", "slogan", "price_label", "price", "price_note")]
    strings += list(copy_js["shot_names"])
    strings += [c["title"] for c in copy_js["cards"]] + [c["desc"] for c in copy_js["cards"]]
    strings += [row[0] for row in C.spec_rows[1:]] + [row[1] for row in C.spec_rows[1:]]
    missing = [s for s in strings if s not in C.brief]
    ok = copy_same and layout_same and not missing
    return ok, (
        f"文案表 {'一致' if copy_same else '不一致'}；版式表 {'一致' if layout_same else '不一致'}；"
        f"文案与规格共 {len(strings)} 条，需求原文里缺 {len(missing)} 条"
        + (f"：{missing}" if missing else "")
    )


def s10_brand(C: Ctx) -> tuple[bool, str]:
    product = "溯壑便携净水壶"
    old = "澄" + "野"  # 拆开写，免得旧品牌名在仓库里多一处字面命中
    ref_text = "".join(
        read_text(REF / name)
        for name in ("index.html", "src/storyboard.js", "src/shot_data.js", "render.py", "README.md")
    )
    inputs_text = read_text(TASK / "02-inputs" / "specs.csv") + read_text(TASK / "02-inputs" / "shotlist.csv")
    has_product = product in ref_text
    no_old = old not in ref_text and old not in inputs_text
    brief_has_old = old in C.brief
    brief_reason = "真实公司" in C.brief and "注册商标" in C.brief and "验收 4" in C.brief
    ok = has_product and no_old and brief_has_old and brief_reason
    return ok, (
        f"成品含「{product}」{'是' if has_product else '否'}；成品与输入不含「{old}」{'是' if no_old else '否'}；"
        f"需求原文写明换名原因 {'是' if brief_has_old and brief_reason else '否'}"
    )


def s11_readme() -> tuple[bool, str]:
    text = read_text(REF / "README.md")
    needed = [
        "03-reference/index.html",
        "python -m http.server 4173 --directory 03-reference",
        "python 03-reference/render.py",
        "python 04-rubric/check.py",
    ]
    missing = [n for n in needed if n not in text]
    mp4_size = MP4.stat().st_size if MP4.is_file() else 0
    ok = not missing and mp4_size > 0
    return ok, f"打开 / 导出 / 判定三条指令缺 {len(missing)} 条；MP4 {mp4_size} 字节"


def s12_gitattributes() -> tuple[bool, str]:
    path = REPO / ".gitattributes"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    ok = text.strip() == "* text=auto eol=lf"
    return ok, f"{rel(path)}：{text.strip()!r}"


# --------------------------------------------------------------------------- 环境


def find_ffprobe() -> str | None:
    return shutil.which("ffprobe")


def find_ffmpeg() -> str | None:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


def probe_mp4(ffprobe: str) -> dict:
    proc = subprocess.run(
        [
            ffprobe, "-v", "error", "-select_streams", "v:0", "-count_frames",
            "-show_entries", "stream=codec_name,pix_fmt,width,height,r_frame_rate,nb_read_frames,duration",
            "-show_entries", "format=duration",
            "-of", "json", str(MP4),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe 退出码 {proc.returncode}：{proc.stderr.strip()[:200]}")
    info = json.loads(proc.stdout)
    stream = info["streams"][0]
    num, den = stream["r_frame_rate"].split("/")
    return {
        "codec": stream["codec_name"],
        "pix_fmt": stream["pix_fmt"],
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "fps": float(num) / float(den),
        "frames": int(stream["nb_read_frames"]),
        "duration": float(stream.get("duration") or info["format"]["duration"]),
    }


def decode_frames(ffmpeg: str):
    cmd = [
        ffmpeg, "-v", "error", "-i", str(MP4),
        "-vf", "scale=in_color_matrix=bt709:in_range=tv:out_range=full",
        "-pix_fmt", "rgb24", "-f", "rawvideo", "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    size = W * H * 3
    n = 0
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            yield n, Image.frombytes("RGB", (W, H), buf)
            n += 1
    finally:
        proc.stdout.close()
        err = proc.stderr.read().decode("utf-8", "replace")
        proc.stderr.close()
        code = proc.wait()
        if code != 0:
            raise RuntimeError(f"ffmpeg 解码退出码 {code}：{err.strip()[:200]}")


def shot_end_frame(C: Ctx, frame: int) -> int:
    """frame 所在镜头的末帧号（按 shotlist.csv 算）。"""
    for row in C.shot_rows[1:]:
        start = int(round(float(row[1]) * 30))
        end = int(round(float(row[2]) * 30)) - 1
        if start <= frame <= end:
            return end
    return TOTAL - 1


def analyse_mp4(C: Ctx, sample_frames: list[int]) -> dict:
    params = C.params("Q4")
    tol = p_int(params, "mp4_settle_tol")
    row_tol = p_int(params, "mp4_row_tol")
    settle = p_map(params, "settle")
    keep_full = set(sample_frames)
    keep_region = {
        name: set(range(exp - tol - 1, min(exp + 3, shot_end_frame(C, exp)) + 1)) for name, exp in settle.items()
    }
    seen = {name: -1 for name in REGIONS}
    scan_from = {name: (0 if name in SCAN_FROM_START else -1) for name in REGIONS}
    series: list[list[list[float]]] = [[] for _ in PATCHES]
    full: dict[int, Image.Image] = {}
    regions: dict[str, dict[int, Image.Image]] = {name: {} for name in REGIONS}
    cards_cleared = -1
    count = 0
    for n, img in decode_frames(C.ffmpeg_path):
        count += 1
        if n in keep_full:
            full[n] = img
        for name, frames in keep_region.items():
            if n in frames:
                regions[name][n] = img.crop(REGIONS[name])
        for i, patch in enumerate(PATCHES):
            series[i].append(list(ImageStat.Stat(img.crop(patch)).mean))
        if cards_cleared < 0 and n >= CARDS_EXIT_FROM and all(
            row_deviation(img, REGIONS[nm]) <= row_tol for nm in CARD_NAMES
        ):
            cards_cleared = n
            for nm in SCAN_AFTER_CARDS:
                scan_from[nm] = n
        for name, box in REGIONS.items():
            if seen[name] < 0 and scan_from[name] >= 0 and n >= scan_from[name] and row_deviation(img, box) > row_tol:
                seen[name] = n
    return {"frames": count, "series": series, "seen": seen, "cards_cleared": cards_cleared, "full": full, "regions": regions}


def start_static_server(directory: Path) -> tuple[subprocess.Popen, int]:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    proc = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", str(directory)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(100):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return proc, port
        except OSError:
            time.sleep(0.05)
    proc.terminate()
    raise RuntimeError("静态站点没有在 5 秒内起来")


def attach_listeners(page, log: dict[str, list]) -> None:
    log["errors"] = []
    log["requests"] = []

    def on_console(msg) -> None:
        if msg.type == "error":
            log["errors"].append(msg.text)

    def on_pageerror(exc) -> None:
        log["errors"].append(str(exc))

    page.on("console", on_console)
    page.on("pageerror", on_pageerror)
    page.on("request", lambda req: log["requests"].append(req.url))


def external_requests(urls: list[str], allowed_prefixes: tuple[str, ...]) -> list[str]:
    return [u for u in urls if not u.startswith(allowed_prefixes) and not u.startswith("data:")]


def on_screen(g: dict) -> bool:
    """画布与控件区都完整落在视口内、互不重叠，且没有横向滚动。"""
    inside = all(
        0 <= b[0] and b[2] <= g["innerWidth"] and 0 <= b[1] and b[3] <= g["innerHeight"] for b in g["buttons"]
    )
    return (
        g["scrollWidth"] <= g["clientWidth"]
        and g["canvasAttr"] == [W, H]
        and 0 <= g["canvas"][0] and g["canvas"][2] <= g["innerWidth"]
        and 0 <= g["canvas"][1] and g["canvas"][3] <= g["innerHeight"]
        and g["controls"][1] >= g["canvas"][3]
        and g["controls"][3] <= g["innerHeight"]
        and inside
    )


# --------------------------------------------------------------------------- 判据


def check_V1(C: Ctx) -> tuple[bool, str]:
    params = C.params("V1")
    lines: list[str] = []
    ok = True
    for spec in p_list(params, "viewports"):
        w, h = (int(v) for v in spec.split("x"))
        C.file_page.set_viewport_size({"width": w, "height": h})
        g = C.file_page.evaluate(GEOMETRY_JS)
        ok = ok and on_screen(g)
        lines.append(
            f"{w}×{h}：scrollWidth {g['scrollWidth']} / clientWidth {g['clientWidth']}，"
            f"画布 {g['canvas'][2] - g['canvas'][0]:.0f}×{g['canvas'][3] - g['canvas'][1]:.0f}（底 {g['canvas'][3]:.0f}）"
            f"，控件顶 {g['controls'][1]:.0f}、底 {g['controls'][3]:.0f}，视口高 {g['innerHeight']}"
        )
    C.file_page.set_viewport_size({"width": 1440, "height": 900})
    return ok, "；".join(lines)


def check_V2(C: Ctx) -> tuple[bool, str]:
    params = C.params("V2")
    v2 = C.probe["v2"]
    names = ["title", "card1", "card2", "card3"]
    min_ink = p_int(params, "min_ink_px")
    min_gap = p_int(params, "min_gap_px")
    has_ink = all(v2[k]["box"] and v2[k]["count"] >= min_ink for k in names)
    gaps = [box_gap(v2[names[i]]["box"], v2[names[j]]["box"]) for i in range(4) for j in range(i + 1, 4)] if has_ink else [-1]
    ok = has_ink and min(gaps) >= min_gap
    measured = "；".join(f"{k} {v2[k]['count']} px / {v2[k]['box']}" for k in names) + f"；两两最小间距 {min(gaps)} px"
    return ok, measured


def check_V3(C: Ctx) -> tuple[bool, str]:
    params = C.params("V3")
    v3 = C.probe["v3"]
    margin = p_int(params, "safe_margin_px")
    amber_min = p_int(params, "amber_min_px")
    box = v3["ink"]["box"]
    ok = v3["amber"] >= amber_min and box is not None
    if ok:
        margins = [box[0], box[1], W - box[2], H - box[3]]
        ok = min(margins) >= margin
        measured = (
            f"琥珀色像素 {v3['amber']}；整帧包围盒 {box}，四边留白 {margins[0]} / {margins[1]} / {margins[2]} / {margins[3]} px"
        )
    else:
        measured = f"琥珀色像素 {v3['amber']}；整帧包围盒 {box}"
    return ok, measured


def check_V4(C: Ctx) -> tuple[bool, str]:
    params = C.params("V4")
    v4 = C.probe["v4"]
    need = p_float(params, "min_contrast")
    ok = all(v >= need for v in v4.values())
    return ok, "、".join(f"{k} {v:.2f}" for k, v in v4.items())


def check_F1(C: Ctx) -> tuple[bool, str]:
    params = C.params("F1")
    samples = p_int_list(params, "sample_frames")
    min_ink = p_int(params, "min_ink_px")
    file_ext = external_requests(C.file_log["requests"], ("file://",))
    http_ext = external_requests(C.http_log["requests"], (C.http_base,))
    small = C.http_small
    http_geo = C.http_page.evaluate(GEOMETRY_JS)
    file_ink = {n: C.probe["inkCounts"][str(n)] for n in samples}
    http_ink = {n: small["ink"][str(n)] for n in samples}
    ok = (
        not C.file_log["errors"] and not C.http_log["errors"]
        and not file_ext and not http_ext
        and C.probe["framesRendered"] == TOTAL
        and C.probe["attr"] == [W, H] and small["attr"] == [W, H]
        and small["hasRenderFrame"] and small["sameTwice"] and C.probe["sameTwice"]
        and on_screen(http_geo)
        and all(v >= min_ink for v in file_ink.values()) and all(v >= min_ink for v in http_ink.values())
    )
    measured = (
        f"file:// 错误 {len(C.file_log['errors'])}、请求 {len(C.file_log['requests'])}（对外 {len(file_ext)}）；"
        f"静态站点 错误 {len(C.http_log['errors'])}、请求 {len(C.http_log['requests'])}（对外 {len(http_ext)}），"
        f"画布与控件同屏 {'是' if on_screen(http_geo) else '否'}；"
        f"renderFrame 渲染 {C.probe['framesRendered']}/{TOTAL} 帧，两次渲染一致 "
        f"{'是' if C.probe['sameTwice'] and small['sameTwice'] else '否'}；"
        f"非背景像素 file:// " + "、".join(f"{n}:{file_ink[n]}" for n in samples)
        + "，静态站点 " + "、".join(f"{n}:{http_ink[n]}" for n in samples)
    )
    return ok, measured


def check_F2(C: Ctx) -> tuple[bool, str]:
    params = C.params("F2")
    fps = p_int(params, "fps")
    step = p_int(params, "step_ms")
    expect = step * fps // 1000
    page = C.file_page
    page.evaluate("window.renderFrame(0)")
    page.click("#btn-play")
    page.evaluate(f"window.__advance({step})")
    page.wait_for_function(f"window.Storyboard.currentFrame() === {expect}", timeout=5000)
    after_play = page.evaluate("window.Storyboard.currentFrame()")
    playing = page.evaluate("window.Storyboard.isPlaying()")
    page.click("#btn-pause")
    page.evaluate(f"window.__advance({step})")
    page.wait_for_timeout(250)
    after_pause = page.evaluate("window.Storyboard.currentFrame()")
    paused = not page.evaluate("window.Storyboard.isPlaying()")
    ok = after_play == expect and playing and after_pause == expect and paused
    return ok, f"播放 {step} ms 后帧号 {after_play}（应为 {expect}）；暂停后再步进 {step} ms 帧号 {after_pause}"


def check_F3(C: Ctx) -> tuple[bool, str]:
    params = C.params("F3")
    target = p_int(params, "frame")
    fps = p_int(params, "fps")
    step = p_int(params, "step_ms")
    expect = target + step * fps // 1000
    page = C.file_page
    page.evaluate("window.renderFrame(0)")
    box = page.evaluate("() => { const b = document.getElementById('timeline').getBoundingClientRect(); return [b.left, b.top, b.width, b.height]; }")
    thumb = 16
    max_value = page.evaluate("Number(document.getElementById('timeline').max)")
    cy = box[1] + box[3] / 2
    tx = box[0] + thumb / 2 + (box[2] - thumb) * target / max_value
    page.mouse.move(box[0] + thumb / 2, cy)
    page.mouse.down()
    page.mouse.move(tx, cy, steps=12)
    page.mouse.up()
    value = page.evaluate("Number(document.getElementById('timeline').value)")
    for _ in range(max_value + 1):
        if value == target:
            break
        page.keyboard.press("ArrowRight" if value < target else "ArrowLeft")
        value = page.evaluate("Number(document.getElementById('timeline').value)")
    dragged = page.evaluate("window.Storyboard.currentFrame()")
    playing = page.evaluate("window.Storyboard.isPlaying()")
    if playing:
        page.click("#btn-pause")
    readout = page.evaluate("document.getElementById('readout').textContent")
    page.click("#btn-play")
    page.wait_for_function(f"window.Storyboard.currentFrame() === {target}", timeout=5000)
    resumed = page.evaluate("window.Storyboard.currentFrame()")
    page.evaluate(f"window.__advance({step})")
    page.wait_for_function(f"window.Storyboard.currentFrame() === {expect}", timeout=5000)
    after = page.evaluate("window.Storyboard.currentFrame()")
    page.click("#btn-pause")
    ok = dragged == target and not playing and resumed == target and after == expect
    return ok, (
        f"鼠标拖动后帧号 {dragged}（{readout}），暂停 {'是' if not playing else '否'}；"
        f"点播放时帧号 {resumed}，再过 {step} ms 帧号 {after}（应为 {expect}）"
    )


def check_F4(C: Ctx) -> tuple[bool, str]:
    params = C.params("F4")
    starts = p_int_list(params, "start_frames")
    tol = p_float(params, "width_tol_px")
    page = C.file_page
    page.evaluate("window.renderFrame(0)")
    segs = page.evaluate(
        "() => Array.from(document.querySelectorAll('#shots .shot')).map((b) => { const r = b.getBoundingClientRect(); return [r.left, r.width]; })"
    )
    durs = [float(row[2]) - float(row[1]) for row in C.shot_rows[1:]]
    gap = min(segs[i + 1][0] - (segs[i][0] + segs[i][1]) for i in range(len(segs) - 1)) if len(segs) > 1 else 0.0
    total_w = segs[-1][0] + segs[-1][1] - segs[0][0] if segs else 0.0
    width_err = 0.0
    if len(segs) == len(durs):
        usable = total_w - gap * (len(segs) - 1)
        width_err = max(abs(segs[i][1] - usable * durs[i] / sum(durs)) for i in range(len(segs)))
    jumped: list[int] = []
    for k in range(len(segs)):
        page.click(f"#shots .shot:nth-child({k + 1})")
        jumped.append(page.evaluate("window.Storyboard.currentFrame()"))
    paused = not page.evaluate("window.Storyboard.isPlaying()")
    ok = len(segs) == p_int(params, "shots") and width_err <= tol and jumped == starts and paused
    return ok, (
        f"镜头段 {len(segs)} 段，宽度最大偏差 {width_err:.2f} px；点击后帧号 {jumped}；保持暂停 {'是' if paused else '否'}"
    )


def check_F5(C: Ctx) -> tuple[bool, str]:
    params = C.params("F5")
    shots = p_int(params, "shots")
    specs = p_int(params, "specs")
    want_clear = p_int(params, "cards_clear_frame")
    want_rows = p_int_list(params, "rows_first_visible")
    segs = C.file_page.evaluate("document.querySelectorAll('#shots .shot').length")
    rows_seen = [C.probe["seen"][f"row{i + 1}"] for i in range(len(want_rows))]
    ok = (
        all(C.rebuild.values())
        and len(C.shot_rows) - 1 == shots and len(C.spec_rows) - 1 == specs and segs == shots
        and C.probe["cardsCleared"] == want_clear and rows_seen == want_rows
    )
    return ok, (
        f"重跑复算 {'全部一致' if all(C.rebuild.values()) else '有差异'}；CSV 行数 {len(C.shot_rows) - 1}/{len(C.spec_rows) - 1}，"
        f"页面镜头段 {segs}；卡片区清空帧 {C.probe['cardsCleared']}；规格首次出现帧 {rows_seen}"
    )


def check_F6(C: Ctx) -> tuple[bool, str]:
    params = C.params("F6")
    tol = p_int(params, "row_tol")
    p = C.probe
    ok = (
        p["frame0RowDev"] <= tol and p["clampLow"] and p["clampHigh"] and p["endStatic"] and p["firstNeLast"]
        and p["readoutNeg"].startswith("帧 0 /") and p["readoutOver"].startswith("帧 299 /")
    )
    return ok, (
        f"第 0 帧行内最大差 {p['frame0RowDev']}；负帧号钳制 {'是' if p['clampLow'] else '否'}；"
        f"超界帧号钳制 {'是' if p['clampHigh'] else '否'}（读数「{p['readoutNeg']}」「{p['readoutOver']}」）；"
        f"末两帧相同 {'是' if p['endStatic'] else '否'}；"
        f"首末帧不同 {'是' if p['firstNeLast'] else '否'}"
    )


def check_Q1(C: Ctx) -> tuple[bool, str]:
    params = C.params("Q1")
    info = C.ffprobe
    tol = p_float(params, "duration_tol")
    ok = (
        info["codec"] == params["codec"] and info["pix_fmt"] == params["pix_fmt"]
        and info["width"] == p_int(params, "width") and info["height"] == p_int(params, "height")
        and abs(info["fps"] - p_float(params, "fps")) < 1e-6
        and info["frames"] == p_int(params, "frames")
        and abs(info["duration"] - p_float(params, "duration_s")) <= tol
    )
    return ok, (
        f"{info['codec']} / {info['pix_fmt']}，{info['width']}×{info['height']}，{info['fps']:.3f} fps，"
        f"{info['frames']} 帧，时长 {info['duration']:.3f} s"
    )


def check_Q2(C: Ctx) -> tuple[bool, str]:
    params = C.params("Q2")
    want = p_int_list(params, "cut_frames")
    thr = p_float(params, "patch_jump")
    web = [jump_frames(s, thr) for s in C.probe["patchSeries"]]
    mp4 = [jump_frames(s, thr) for s in C.mp4["series"]]
    ok = all(j == want for j in web + mp4)
    return ok, f"网页跳变帧 {web[0]} / {web[1]}；MP4 跳变帧 {mp4[0]} / {mp4[1]}（应为 {want}）"


def check_Q3(C: Ctx) -> tuple[bool, str]:
    params = C.params("Q3")
    frames = p_int_list(params, "frames")
    max_mad = p_float(params, "max_mad")
    max_block = p_float(params, "max_block_mad")
    block = p_int(params, "block_px")
    pad = p_int(params, "text_pad_px")
    min_blocks = p_int(params, "min_blocks")
    cols, rows = W // block, H // block
    lines: list[str] = []
    ok = True
    for n in frames:
        data = C.probe["png"][str(n)].split(",", 1)[1]
        web = Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
        diff = ImageChops.difference(web, C.mp4["full"][n])
        small = diff.resize((cols, rows), Image.BOX)
        bands = [list(band.tobytes()) for band in small.split()]
        # 与文字包围盒相交的块不参与比对：文字字形随系统字体变化
        is_text = [False] * (cols * rows)
        for box in C.probe["textBoxes"][str(n)]:
            x0, y0, x1, y1 = box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad
            for by in range(max(0, int(y0 // block)), min(rows, int(math.ceil(y1 / block)))):
                for bx in range(max(0, int(x0 // block)), min(cols, int(math.ceil(x1 / block)))):
                    is_text[by * cols + bx] = True
        free = [i for i in range(cols * rows) if not is_text[i]]
        mad = sum(bands[0][i] + bands[1][i] + bands[2][i] for i in free) / (3 * len(free)) if free else 255.0
        bmax = max(max(bands[c][i] for c in range(3)) for i in free) if free else 255.0
        ok = ok and len(free) >= min_blocks and mad <= max_mad and bmax <= max_block
        lines.append(f"{n}: {mad:.3f} / {bmax:.0f}（{len(free)} 块）")
    return ok, "帧（非文字块平均绝对差 / 分块最大 / 参与块数）：" + "，".join(lines)


def check_Q4(C: Ctx) -> tuple[bool, str]:
    params = C.params("Q4")
    want_seen = p_map(params, "first_visible")
    want_settle = p_map(params, "settle")
    tol = p_int(params, "mp4_settle_tol")
    static_mad = p_float(params, "mp4_static_mad")
    names = list(want_seen)
    web_seen = {k: C.probe["seen"][k] for k in names}
    web_settle = {k: C.probe["settle"][k] for k in names}
    mp4_seen = {k: C.mp4["seen"][k] for k in names}
    mp4_settle: dict[str, int] = {}
    static_at_expected: dict[str, bool] = {}
    moving_before: dict[str, bool] = {}
    for name in names:
        exp = want_settle[name]
        crops = C.mp4["regions"][name]
        after = min(exp + 3, shot_end_frame(C, exp))
        ref = crops[after]
        mads = {n: region_mad(crops[n], ref) for n in range(exp - tol - 1, after + 1)}
        moving_before[name] = mads[exp - tol - 1] > static_mad
        static_at_expected[name] = all(mads[m] <= static_mad for m in range(exp, after + 1))
        measured = -1
        for n in range(exp - tol, after + 1):
            if all(mads[m] <= static_mad for m in range(n, after + 1)):
                measured = n
                break
        mp4_settle[name] = measured
    bad_seen = [k for k in names if web_seen[k] != want_seen[k] or mp4_seen[k] != want_seen[k]]
    bad_settle = [k for k in names if web_settle[k] != want_settle[k] or not static_at_expected[k]]
    bad_dir = [k for k in names if not enters_from(C.probe["firstBox"].get(k), REGIONS[k], ENTER_EDGE[k])]
    ok = (
        web_seen == want_seen and web_settle == want_settle
        and mp4_seen == want_seen
        and all(static_at_expected.values())
        and all(moving_before.values())
        and not bad_dir
    )
    measured = (
        "网页首个可见帧 " + "、".join(f"{k} {web_seen[k]}" for k in names)
        + "；网页到位帧 " + "、".join(f"{k} {web_settle[k]}" for k in names)
        + "；MP4 首个可见帧 " + "、".join(f"{k} {mp4_seen[k]}" for k in names)
        + "；MP4 到位帧偏差 " + "、".join(f"{k} {mp4_settle[k] - want_settle[k]:+d}" for k in names)
    )
    if bad_seen or bad_settle:
        measured += f"；不符的首个可见帧 {bad_seen}，不符的到位帧 {bad_settle}"
    if bad_dir:
        measured += f"；入场面不符 {bad_dir}"
    return ok, measured


CRITERIA = {
    "V1": check_V1,
    "V2": check_V2,
    "V3": check_V3,
    "V4": check_V4,
    "F1": check_F1,
    "F2": check_F2,
    "F3": check_F3,
    "F4": check_F4,
    "F5": check_F5,
    "F6": check_F6,
    "Q1": check_Q1,
    "Q2": check_Q2,
    "Q3": check_Q3,
    "Q4": check_Q4,
}


# --------------------------------------------------------------------------- 主流程


def run_checks(report: Report, cid: str, fn, C: Ctx) -> None:
    item = C.rubric[cid]
    try:
        ok, measured = fn(C)
    except Exception as exc:  # 任何异常都算这一条不通过，并写明原因
        ok, measured = False, f"判定时出错：{type(exc).__name__}: {exc}"
    report.add(item["group"], cid, f"{item['title']}（{'、'.join(item['r'])}）", ok, measured)


def main() -> int:
    print("== 12292 溯壑便携净水壶 10 秒介绍动画 · 自动判定 ==")

    try:
        rubric, group_counts = parse_rubric()
    except Exception as exc:
        print(f"FAIL  [结构] S-00  rubric.md 解析失败｜实测：{exc}")
        print("结论：rubric.md 无法解析")
        return 1
    missing_ids = sorted(set(CRITERIA) - set(rubric))
    if missing_ids or group_counts != GROUP_COUNTS:
        print(
            f"FAIL  [结构] S-04  rubric 三组条数与断言｜实测：rubric.md 缺判据 {missing_ids}，"
            f"各组条数 {group_counts}（应为 {GROUP_COUNTS}）"
        )
        print("结论：未通过（rubric.md 不完整）")
        return 1

    missing_env: list[str] = []
    ffprobe = find_ffprobe()
    if not ffprobe:
        missing_env.append("ffprobe（请安装 FFmpeg 并加入 PATH）")
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        missing_env.append("ffmpeg（pip install imageio-ffmpeg）")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        missing_env.append(f"Playwright（pip install playwright && playwright install chromium；{exc}）")
        sync_playwright = None
    if missing_env:
        print("环境缺失：" + "；".join(missing_env))
        print("结论：未判定（缺环境依赖，不假装通过）")
        return 2

    C = Ctx(rubric)
    C.ffprobe_path, C.ffmpeg_path = ffprobe, ffmpeg
    C.brief = read_text(TASK / "01-brief" / "需求原文.md")

    report = Report()
    structure = [
        ("S-01", "目录与合同点名文件", s01_files),
        ("S-02", "两份 CSV 的字段名与行数", lambda: s02_csv(C)),
        ("S-03", "R1–R9 与判据互相对得上", lambda: s03_requirements(C)),
        ("S-04", "rubric 三组条数与断言", lambda: s04_rubric_shape(C, group_counts)),
        ("S-05", "来源与授权.md 覆盖每个文件", s05_licenses),
        ("S-06", "选题三处吻合", lambda: s06_topic(C)),
        ("S-07", "零外链与空 favicon", s07_no_external),
        ("S-08", "build_shots.py 复算", lambda: s08_rebuild(C)),
        ("S-09", "文案表、版式表与需求原文一致", lambda: s09_tables(C)),
        ("S-10", "品牌名与换名说明", lambda: s10_brand(C)),
        ("S-11", "README 三条指令与 MP4", s11_readme),
        ("S-12", ".gitattributes", s12_gitattributes),
    ]
    for sid, title, fn in structure:
        try:
            ok, measured = fn()
        except Exception as exc:
            ok, measured = False, f"检查时出错：{type(exc).__name__}: {exc}"
        report.add("结构", sid, title, ok, measured)
    report.dump()

    try:
        C.ffprobe = probe_mp4(ffprobe)
    except Exception as exc:
        print(f"FAIL  [环境] ffprobe 读 MP4 失败｜实测：{exc}")
        print("结论：未判定（MP4 读不出来）")
        return 2

    server, port = start_static_server(REF)
    try:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception as exc:
                print(f"环境缺失：Playwright 的 Chromium 起不来（playwright install chromium）。原因：{exc}")
                print("结论：未判定（缺环境依赖，不假装通过）")
                return 2
            try:
                C.file_page = browser.new_page(viewport={"width": 1440, "height": 900})
                C.file_page.add_init_script(FAKE_CLOCK_JS)
                attach_listeners(C.file_page, C.file_log)
                C.file_page.goto((REF / "index.html").as_uri(), wait_until="load")
                C.file_page.wait_for_function("typeof window.renderFrame === 'function'")

                C.http_base = f"http://127.0.0.1:{port}/"
                C.http_page = browser.new_page(viewport={"width": 1280, "height": 720})
                attach_listeners(C.http_page, C.http_log)
                C.http_page.goto(C.http_base + "index.html", wait_until="load")
                C.http_page.wait_for_function("typeof window.renderFrame === 'function'")

                f1 = C.params("F1")
                q3 = C.params("Q3")
                q4 = C.params("Q4")
                probe_args = {
                    "width": W,
                    "height": H,
                    "total": TOTAL,
                    "regions": REGIONS,
                    "scanFromStart": SCAN_FROM_START,
                    "scanAfterCards": SCAN_AFTER_CARDS,
                    "cardNames": CARD_NAMES,
                    "cardsExitFrom": CARDS_EXIT_FROM,
                    "patches": PATCHES,
                    "rowTol": p_int(C.params("F6"), "row_tol"),
                    "sampleFrames": p_int_list(f1, "sample_frames"),
                    "inkTol": p_int(f1, "ink_tol"),
                    "pngFrames": p_int_list(q3, "frames"),
                    "detFrame": p_int(C.params("V2"), "frame"),
                    "v2Frame": p_int(C.params("V2"), "frame"),
                    "v2Zones": V2_ZONES,
                    "v2InkTol": p_int(C.params("V2"), "ink_tol"),
                    "v4Zones": V4_ZONES,
                    "v3Frame": p_int(C.params("V3"), "frame"),
                    "v3InkTol": p_int(C.params("V3"), "ink_tol"),
                    "priceBox": PRICE_BOX,
                    "amber": AMBER,
                    "amberTol": p_int(C.params("V3"), "amber_tol"),
                }
                C.probe = C.file_page.evaluate(PROBE_JS, probe_args)
                C.http_small = C.http_page.evaluate(
                    SMALL_PROBE_JS,
                    {
                        "width": W,
                        "height": H,
                        "detFrame": probe_args["detFrame"],
                        "sampleFrames": probe_args["sampleFrames"],
                        "inkTol": probe_args["inkTol"],
                    },
                )
                C.mp4 = analyse_mp4(C, probe_args["pngFrames"])

                for cid in ("V1", "V2", "V3", "V4", "F1", "F2", "F3", "F4", "F5", "F6", "Q1", "Q2", "Q3", "Q4"):
                    run_checks(report, cid, CRITERIA[cid], C)
            finally:
                browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except Exception:
            server.kill()

    report.dump(skip_structure=True)
    struct_rows = [r for r in report.rows if r[0] == "结构"]
    struct_pass = sum(1 for r in struct_rows if r[3])
    parts = []
    for group in ("视觉", "功能", "定量"):
        rows = [r for r in report.rows if r[0] == group]
        parts.append(f"{group} {sum(1 for r in rows if r[3])}/{len(rows)}")
    crit_rows = [r for r in report.rows if r[0] != "结构"]
    crit_pass = sum(1 for r in crit_rows if r[3])
    print(f"汇总：结构 {struct_pass}/{len(struct_rows)} PASS；判据 {crit_pass}/{len(crit_rows)} PASS（{'、'.join(parts)}）")
    failed = [r[1] for r in report.rows if not r[3]]
    if failed:
        print(f"结论：未通过（{len(failed)} 条）：{'、'.join(failed)}")
        return 1
    print("结论：全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
