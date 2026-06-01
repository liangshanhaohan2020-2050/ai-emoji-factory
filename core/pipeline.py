"""端到端流水线：读取大图 -> 智能切分 -> 导出优化子图。

供 GUI 与 CLI 共用，保证两端行为一致。
"""
from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import List, Tuple, Union

from .exporter import DEFAULT_MAX_BYTES, DEFAULT_SIZE, export_cells
from .segmenter import SegmentResult, segment_file

PathLike = Union[str, Path]

# 支持的输入扩展名
SUPPORTED_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}


@dataclasses.dataclass
class ProcessReport:
    """单张大图的处理结果汇报。"""

    src: Path
    out_dir: Path
    files: List[Path]
    mode: str           # 'smart' | 'equal'
    ok: bool = True
    error: str = ""


def process_file(
    path: PathLike,
    grid: Tuple[int, int] = (3, 3),
    size: int = DEFAULT_SIZE,
    wechat_optimize: bool = True,
    trim_cells: bool = True,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> ProcessReport:
    """处理单张大图，返回 ProcessReport（异常不抛出，封装进 report.error）。"""
    src = Path(path)
    try:
        result: SegmentResult = segment_file(src, grid=grid, trim_cells=trim_cells)
        out_dir, files = export_cells(
            result.cells,
            src,
            size=size,
            wechat_optimize=wechat_optimize,
            max_bytes=max_bytes,
        )
        return ProcessReport(src=src, out_dir=out_dir, files=files, mode=result.mode)
    except Exception as exc:  # noqa: BLE001 - 汇报而非崩溃
        return ProcessReport(src=src, out_dir=Path(), files=[], mode="", ok=False, error=str(exc))


def collect_images(paths: List[PathLike]) -> List[Path]:
    """从文件/文件夹路径列表收集所有受支持的图片（用于批量模式）。"""
    found: List[Path] = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and child.suffix.lower() in SUPPORTED_EXTS:
                    found.append(child)
        elif p.is_file() and p.suffix.lower() in SUPPORTED_EXTS:
            found.append(p)
    return found
