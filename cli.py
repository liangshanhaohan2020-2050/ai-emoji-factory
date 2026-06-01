"""命令行入口：本地九宫格切图引擎（无界面，可用于批量/脚本/CI）。

用法示例：
    python cli.py 大图.png
    python cli.py ./素材文件夹 --size 240
    python cli.py a.png b.png --no-wechat        # 保持高清原比例
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from core.pipeline import collect_images, process_file


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="AI 表情包工厂 - 本地九宫格切图引擎 (CLI)")
    p.add_argument("inputs", nargs="+", help="图片文件或文件夹（支持批量）")
    p.add_argument("--size", type=int, default=240, help="表情包正方形边长，默认 240")
    p.add_argument("--no-wechat", action="store_true", help="关闭微信优化，保持高清原比例")
    p.add_argument("--no-trim", action="store_true", help="关闭单 cell 内边距修整")
    p.add_argument("--grid", default="3x3", help="切分网格，默认 3x3")
    return p


def parse_grid(text: str) -> tuple[int, int]:
    rows, cols = text.lower().split("x")
    return int(rows), int(cols)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    grid = parse_grid(args.grid)
    images = collect_images([Path(i) for i in args.inputs])
    if not images:
        print("未找到可处理的图片。", file=sys.stderr)
        return 1

    print(f"待处理 {len(images)} 张大图，网格 {grid[0]}x{grid[1]}")
    failures = 0
    for img in images:
        report = process_file(
            img,
            grid=grid,
            size=args.size,
            wechat_optimize=not args.no_wechat,
            trim_cells=not args.no_trim,
        )
        if report.ok:
            print(f"[OK][{report.mode:>5}] {img.name} -> {report.out_dir}  ({len(report.files)} 张)")
        else:
            failures += 1
            print(f"[ERR] {img.name}: {report.error}", file=sys.stderr)

    print(f"完成。成功 {len(images) - failures} / {len(images)}")
    return 0 if failures == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
