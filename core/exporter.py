"""输出优化模块。

职责：
- 在原图同级目录自动新建文件夹：原文件名_切图_时间戳/
- 子图统一输出为 PNG（保留透明通道）
- 表情包优化：保持比例缩放并填充为正方形 240x240（不变形），体积压到 1MB 内
"""
from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path
from typing import List, Tuple, Union

import cv2
import numpy as np
from PIL import Image

PathLike = Union[str, Path]

DEFAULT_SIZE = 240
DEFAULT_MAX_BYTES = 1024 * 1024  # 1MB


def make_output_dir(src_path: PathLike) -> Path:
    """在源文件同级目录创建 原文件名_切图_时间戳/ 文件夹。"""
    src = Path(src_path)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = src.parent / f"{src.stem}_切图_{stamp}"
    # 避免极端情况下同一秒内重名
    suffix = 1
    base = out
    while out.exists():
        out = base.parent / f"{base.name}_{suffix}"
        suffix += 1
    out.mkdir(parents=True, exist_ok=True)
    return out


def _to_pil(cell: np.ndarray) -> Image.Image:
    """OpenCV BGR/BGRA -> PIL RGBA。"""
    if cell.ndim == 2:
        cell = cv2.cvtColor(cell, cv2.COLOR_GRAY2BGR)
    if cell.shape[2] == 4:
        rgba = cv2.cvtColor(cell, cv2.COLOR_BGRA2RGBA)
        return Image.fromarray(rgba, "RGBA")
    rgb = cv2.cvtColor(cell, cv2.COLOR_BGR2RGB)
    return Image.fromarray(rgb, "RGB").convert("RGBA")


def fit_square(pil_img: Image.Image, size: int = DEFAULT_SIZE) -> Image.Image:
    """保持长宽比缩放，并填充透明背景到 size x size 正方形（不变形）。"""
    img = pil_img.convert("RGBA")
    w, h = img.size
    if w == 0 or h == 0:
        return Image.new("RGBA", (size, size), (0, 0, 0, 0))
    scale = size / max(w, h)
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    img = img.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(img, ((size - nw) // 2, (size - nh) // 2), img)
    return canvas


def _encode_png_under_size(pil_img: Image.Image, max_bytes: int) -> bytes:
    """编码为 PNG，必要时通过调色板量化把体积压到 max_bytes 内。"""
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG", optimize=True)
    data = buf.getvalue()
    if len(data) <= max_bytes:
        return data

    # 逐步量化颜色数直到达标（保留 alpha）
    for colors in (256, 128, 64, 32):
        q = pil_img.convert("RGBA").quantize(colors=colors, method=Image.FASTOCTREE)
        buf = io.BytesIO()
        q.save(buf, format="PNG", optimize=True)
        data = buf.getvalue()
        if len(data) <= max_bytes:
            return data
    return data  # 已尽力压缩，返回最小结果


def export_cells(
    cells: List[np.ndarray],
    src_path: PathLike,
    size: int = DEFAULT_SIZE,
    wechat_optimize: bool = True,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> Tuple[Path, List[Path]]:
    """将子图列表导出为 1.png..N.png。

    - wechat_optimize=True: 缩放填充为 size x size 正方形（表情包标准）。
    - wechat_optimize=False: 保持原始切图尺寸（高清），仅保证 <max_bytes。

    返回 (输出目录, 各文件路径列表)。
    """
    out_dir = make_output_dir(src_path)
    paths: List[Path] = []
    for i, cell in enumerate(cells, start=1):
        pil = _to_pil(cell)
        if wechat_optimize:
            pil = fit_square(pil, size)
        data = _encode_png_under_size(pil, max_bytes)
        p = out_dir / f"{i}.png"
        p.write_bytes(data)
        paths.append(p)
    return out_dir, paths
