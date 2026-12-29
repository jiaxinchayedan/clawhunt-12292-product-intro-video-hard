#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/build_shots.py —— 分镜表与规格表的生成与转换。

脚本里没有随机量（分镜与规格是写死的自拟表），所以每次运行的结果逐字节相同。

用法（在 task/ 目录下运行；路径按脚本位置解析，从别处运行也可以）：

    python tools/build_shots.py                 # 读 02-inputs/*.csv → 写 03-reference/src/shot_data.js
    python tools/build_shots.py --seed          # 先把脚本内置的自拟表写成两份 CSV，再转成 shot_data.js
    python tools/build_shots.py --inputs DIR --out FILE
                                                # 指定输入目录与输出文件（判定脚本复算时用）

easing 字段的写法是「缓动名@入场秒」：缓动名决定入场曲线，@ 后面的秒数是这段镜头里元素入场的时长。
镜头切换帧号 = start_s × 30，规格出现帧号 = reveal_s × 30，两者都必须是整数帧，否则报错。
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
FPS = 30
WIDTH = 1280
HEIGHT = 720

# 页面与 render.py 都实现了这三条入场曲线（退场另用固定的 easeInCubic）。
EASE_NAMES = ("easeOutCirc", "easeInOutQuint", "easeInOutBack")

SHOT_HEADER = ["shot_id", "start_s", "end_s", "easing"]
SPEC_HEADER = ["spec_key", "spec_value", "reveal_s"]

# 自拟分镜表：10 秒五段，切换点 1.7 / 4.3 / 6.1 / 8.3 秒（帧 51 / 129 / 183 / 249）。
SEED_SHOTS = [
    ("S1", "0.0", "1.7", "easeOutCirc@1.0s"),
    ("S2", "1.7", "4.3", "easeOutCirc@0.9s"),
    ("S3", "4.3", "6.1", "easeInOutQuint@1.5s"),
    ("S4", "6.1", "8.3", "easeOutCirc@0.4s"),
    ("S5", "8.3", "10.0", "easeInOutBack@0.7s"),
]

# 自拟规格表：四行，逐行出现。
SEED_SPECS = [
    ("容量", "600 毫升", "6.6"),
    ("尺寸", "76×214 毫米", "7.0"),
    ("净重", "296 克", "7.4"),
    ("滤芯寿命", "1200 升", "7.8"),
]


def frame_of(seconds: float, what: str) -> int:
    """秒 → 帧号；不是整数帧就报错（分镜时间轴必须落在整帧上）。"""
    value = seconds * FPS
    nearest = round(value)
    if abs(value - nearest) > 1e-6:
        raise ValueError(f"{what}={seconds} 秒不在整数帧上（×{FPS} = {value}）")
    return int(nearest)


def parse_easing(text: str, what: str) -> tuple[str, float]:
    match = re.fullmatch(r"([A-Za-z]+)@([0-9]+(?:\.[0-9]+)?)s", text)
    if not match:
        raise ValueError(f"{what}: easing 字段 {text!r} 不是「缓动名@入场秒」的写法")
    name, seconds = match.group(1), float(match.group(2))
    if name not in EASE_NAMES:
        raise ValueError(f"{what}: 未知缓动 {name!r}（可用：{', '.join(EASE_NAMES)}）")
    if seconds <= 0:
        raise ValueError(f"{what}: 入场时长必须大于 0")
    return name, seconds


def csv_text(header: list[str], rows: list[tuple[str, ...]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue()


def write_inputs(inputs_dir: Path) -> None:
    inputs_dir.mkdir(parents=True, exist_ok=True)
    (inputs_dir / "shotlist.csv").write_text(csv_text(SHOT_HEADER, SEED_SHOTS), encoding="utf-8", newline="")
    (inputs_dir / "specs.csv").write_text(csv_text(SPEC_HEADER, SEED_SPECS), encoding="utf-8", newline="")


def read_csv(path: Path, header: list[str]) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        rows = [row for row in reader if row]
    if not rows:
        raise ValueError(f"{path.name} 是空文件")
    if rows[0] != header:
        raise ValueError(f"{path.name} 表头应为 {','.join(header)}，实际为 {','.join(rows[0])}")
    for row in rows[1:]:
        if len(row) != len(header):
            raise ValueError(f"{path.name} 有列数不对的行：{row}")
    return [dict(zip(header, row)) for row in rows[1:]]


def build_data(shot_rows: list[dict[str, str]], spec_rows: list[dict[str, str]]) -> dict:
    shots = []
    for index, row in enumerate(shot_rows):
        what = f"shotlist.csv 第 {index + 2} 行（{row['shot_id']}）"
        start_s = float(row["start_s"])
        end_s = float(row["end_s"])
        if end_s <= start_s:
            raise ValueError(f"{what}: end_s 必须大于 start_s")
        if index == 0 and start_s != 0:
            raise ValueError(f"{what}: 第一段镜头必须从 0 秒开始")
        if index > 0 and abs(start_s - shots[-1]["end_s"]) > 1e-9:
            raise ValueError(f"{what}: 起点 {start_s} 与上一段终点 {shots[-1]['end_s']} 不相接")
        ease_name, enter_s = parse_easing(row["easing"], what)
        if enter_s > end_s - start_s:
            raise ValueError(f"{what}: 入场时长 {enter_s} 秒超过镜头本身的时长")
        start_frame = frame_of(start_s, f"{what} start_s")
        end_frame = frame_of(end_s, f"{what} end_s") - 1
        shots.append(
            {
                "shot_id": row["shot_id"],
                "start_s": start_s,
                "end_s": end_s,
                "easing": row["easing"],
                "ease_name": ease_name,
                "enter_s": enter_s,
                "start_frame": start_frame,
                "end_frame": end_frame,
            }
        )

    specs = []
    for index, row in enumerate(spec_rows):
        what = f"specs.csv 第 {index + 2} 行（{row['spec_key']}）"
        reveal_s = float(row["reveal_s"])
        reveal_frame = frame_of(reveal_s, f"{what} reveal_s")
        shot = next((s for s in shots if s["start_s"] <= reveal_s < s["end_s"]), None)
        if shot is None:
            raise ValueError(f"{what}: reveal_s={reveal_s} 不在任何镜头内")
        if reveal_s + shot["enter_s"] > shot["end_s"] + 1e-9:
            raise ValueError(f"{what}: 入场会越过镜头终点 {shot['end_s']} 秒")
        if specs and reveal_frame <= specs[-1]["reveal_frame"]:
            raise ValueError(f"{what}: 规格必须按出现时间逐行递增")
        specs.append(
            {
                "spec_key": row["spec_key"],
                "spec_value": row["spec_value"],
                "reveal_s": reveal_s,
                "reveal_frame": reveal_frame,
            }
        )

    duration_s = shots[-1]["end_s"]
    return {
        "fps": FPS,
        "width": WIDTH,
        "height": HEIGHT,
        "duration_s": duration_s,
        "total_frames": frame_of(duration_s, "总时长"),
        "shots": shots,
        "specs": specs,
    }


def render_js(data: dict) -> str:
    body = json.dumps(data, ensure_ascii=False, indent=2)
    return (
        "// 本文件由 tools/build_shots.py 生成，请勿手改。\n"
        "// 源数据：02-inputs/shotlist.csv、02-inputs/specs.csv\n"
        "window.SHOT_DATA = "
        + body
        + ";\n"
    )


def main(argv: list[str] | None = None) -> int:
    # 任何控制台编码下都不因输出崩溃：统一按 UTF-8、LF 换行输出，编不出的字符用替代符
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", newline="\n")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="分镜表与规格表 → src/shot_data.js")
    parser.add_argument("--seed", action="store_true", help="先由脚本内置的自拟表写出两份 CSV")
    parser.add_argument("--inputs", type=Path, default=TASK / "02-inputs", help="CSV 所在目录")
    parser.add_argument("--out", type=Path, default=TASK / "03-reference" / "src" / "shot_data.js", help="输出文件")
    args = parser.parse_args(argv)

    if args.seed:
        write_inputs(args.inputs)

    shot_rows = read_csv(args.inputs / "shotlist.csv", SHOT_HEADER)
    spec_rows = read_csv(args.inputs / "specs.csv", SPEC_HEADER)
    data = build_data(shot_rows, spec_rows)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_js(data), encoding="utf-8", newline="")
    print(
        f"wrote {args.out.name}: {len(data['shots'])} shots, {len(data['specs'])} specs, "
        f"{data['total_frames']} frames / {data['duration_s']} s"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
