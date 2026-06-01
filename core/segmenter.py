"""核心九宫格切图引擎。

支持两种切分策略，并自动选择：
- smart: 基于前景投影检测网格 gutter（分隔白边/黑线/透明缝隙），
         适配 ChatGPT 生成的不均匀白边、网格线不绝对对齐的图片。
- equal: 3x3 物理等分（完美 1:1、无明显网格线的场景）。

处理流程：
1. 估计背景色（取四边像素中位数），生成前景掩膜。
2. 裁掉外部不均匀边缘（content box），消除不规则白边。
3. 在内容区内，沿横/纵方向用前景投影在 1/3、2/3 附近搜索 gutter（投影谷底）。
4. 若 gutter 明显（谷底远低于中位数）→ smart；否则回退 equal 等分。
5. 可选：对每个 cell 做温和的内边距修整，保证主体完整、居中、不变形。

约定：所有图像为 OpenCV 的 BGR 或 BGRA（uint8）数组。
"""
from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import List, Sequence, Tuple, Union

import cv2
import numpy as np

PathLike = Union[str, Path]


@dataclasses.dataclass
class SegmentResult:
    """切图结果。"""

    cells: List[np.ndarray]            # 9 张子图，标准顺序（左→右，上→下）
    mode: str                          # 'smart' | 'equal'
    content_box: Tuple[int, int, int, int]  # 检测到的内容区 (x0, y0, x1, y1)
    col_cuts: List[int]                # 相对内容区的纵向切线 x 坐标（含 0 与宽）
    row_cuts: List[int]                # 相对内容区的横向切线 y 坐标（含 0 与高）


# --------------------------------------------------------------------------- #
# 读取
# --------------------------------------------------------------------------- #
def load_image(path: PathLike) -> np.ndarray:
    """读取图片为 BGR/BGRA 数组。

    使用 np.fromfile + cv2.imdecode 而非 cv2.imread，
    以正确支持 Windows 下的中文/非 ASCII 路径。
    """
    path = Path(path)
    data = np.fromfile(str(path), dtype=np.uint8)
    if data.size == 0:
        raise ValueError(f"文件为空或无法访问: {path}")
    img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError(f"无法解码图片（格式不支持？）: {path}")
    if img.ndim == 2:  # 灰度 -> BGR
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    return img


# --------------------------------------------------------------------------- #
# 背景估计 / 前景掩膜
# --------------------------------------------------------------------------- #
def _estimate_bg_color(bgr: np.ndarray) -> np.ndarray:
    """从四条边的像素估计背景色（中位数），对白边/黑边都稳健。"""
    h, w = bgr.shape[:2]
    edges = np.concatenate(
        [
            bgr[0, :, :].reshape(-1, 3),
            bgr[h - 1, :, :].reshape(-1, 3),
            bgr[:, 0, :].reshape(-1, 3),
            bgr[:, w - 1, :].reshape(-1, 3),
        ],
        axis=0,
    )
    return np.median(edges, axis=0)


def _foreground_mask(img: np.ndarray, color_thresh: int = 28) -> np.ndarray:
    """生成前景掩膜：True = 内容像素，False = 背景/缝隙。

    - 若带 alpha 通道：透明区域视为背景。
    - 否则：与背景色色差大于阈值的像素视为前景。
    """
    if img.shape[2] == 4:
        bgr = img[:, :, :3]
        alpha = img[:, :, 3]
        fg_alpha = alpha > 16
    else:
        bgr = img
        fg_alpha = np.ones(img.shape[:2], dtype=bool)

    bg = _estimate_bg_color(bgr).astype(np.int16)
    diff = np.linalg.norm(bgr.astype(np.int16) - bg, axis=2)
    fg_color = diff > color_thresh
    return fg_color & fg_alpha


# --------------------------------------------------------------------------- #
# 内容区裁剪
# --------------------------------------------------------------------------- #
def _content_box(mask: np.ndarray, noise_frac: float = 0.01) -> Tuple[int, int, int, int]:
    """根据前景掩膜计算内容外接框，忽略零星噪点。"""
    h, w = mask.shape
    col_fg = mask.sum(axis=0)
    row_fg = mask.sum(axis=1)
    col_keep = np.where(col_fg > noise_frac * h)[0]
    row_keep = np.where(row_fg > noise_frac * w)[0]
    if col_keep.size == 0 or row_keep.size == 0:
        return (0, 0, w, h)  # 整张图都是背景，放弃裁剪
    return (int(col_keep[0]), int(row_keep[0]), int(col_keep[-1]) + 1, int(row_keep[-1]) + 1)


# --------------------------------------------------------------------------- #
# gutter（切线）检测
# --------------------------------------------------------------------------- #
def _find_cuts(profile: np.ndarray, n: int = 3, search_frac: float = 0.18) -> List[int]:
    """在前景投影 profile 中，于 k/n 附近搜索谷底作为切线位置。

    返回 n-1 个内部切线索引（不含两端）。
    """
    length = len(profile)
    cuts: List[int] = []
    for k in range(1, n):
        center = int(round(length * k / n))
        win = max(1, int(length * search_frac))
        lo = max(1, center - win)
        hi = min(length - 1, center + win)
        if hi <= lo:
            cuts.append(center)
            continue
        seg = profile[lo:hi]
        cuts.append(lo + int(np.argmin(seg)))
    return cuts


def _gutters_significant(profile: np.ndarray, cuts: Sequence[int], ratio: float = 0.35) -> bool:
    """判断切线处是否为明显的 gutter（投影谷底远低于整体中位数）。"""
    med = float(np.median(profile))
    if med <= 1e-6:
        return False
    valley = float(np.mean([profile[c] for c in cuts]))
    return valley < ratio * med


# --------------------------------------------------------------------------- #
# 单 cell 修整
# --------------------------------------------------------------------------- #
def _trim_cell(cell: np.ndarray, pad_frac: float = 0.04, max_trim_frac: float = 0.30) -> np.ndarray:
    """温和修整单个 cell 的纯背景内边距，使主体居中完整。

    - 仅修整确实为背景的边缘；保留少量 padding。
    - 限制最大修整比例，避免误裁掉贴边主体。
    """
    h, w = cell.shape[:2]
    mask = _foreground_mask(cell)
    if not mask.any():
        return cell  # 全背景，原样返回（理论上不该发生）
    x0, y0, x1, y1 = _content_box(mask)

    pad_x = int(w * pad_frac)
    pad_y = int(h * pad_frac)
    x0 = max(0, x0 - pad_x)
    y0 = max(0, y0 - pad_y)
    x1 = min(w, x1 + pad_x)
    y1 = min(h, y1 + pad_y)

    # 限制修整幅度，防止贴边主体被裁
    max_tx = int(w * max_trim_frac)
    max_ty = int(h * max_trim_frac)
    x0 = min(x0, max_tx)
    y0 = min(y0, max_ty)
    x1 = max(x1, w - max_tx)
    y1 = max(y1, h - max_ty)

    if x1 - x0 < 2 or y1 - y0 < 2:
        return cell
    return cell[y0:y1, x0:x1]


# --------------------------------------------------------------------------- #
# 主入口
# --------------------------------------------------------------------------- #
def segment_image(
    img: np.ndarray,
    grid: Tuple[int, int] = (3, 3),
    trim_cells: bool = True,
) -> SegmentResult:
    """将一张大图切分为 grid 指定的子图网格（默认 3x3）。

    返回的 cells 按标准顺序排列：从左到右，从上到下。
    """
    rows, cols = grid
    mask = _foreground_mask(img)
    cx0, cy0, cx1, cy1 = _content_box(mask)
    content = img[cy0:cy1, cx0:cx1]
    content_mask = mask[cy0:cy1, cx0:cx1]
    ch, cw = content.shape[:2]

    # 沿两轴的前景投影
    col_profile = content_mask.sum(axis=0).astype(np.float64)  # 每列前景量 -> 用于纵向切线
    row_profile = content_mask.sum(axis=1).astype(np.float64)  # 每行前景量 -> 用于横向切线

    col_internal = _find_cuts(col_profile, n=cols)
    row_internal = _find_cuts(row_profile, n=rows)

    smart_col = _gutters_significant(col_profile, col_internal) if col_internal else False
    smart_row = _gutters_significant(row_profile, row_internal) if row_internal else False

    if smart_col and smart_row:
        mode = "smart"
    else:
        mode = "equal"
        col_internal = [int(round(cw * k / cols)) for k in range(1, cols)]
        row_internal = [int(round(ch * k / rows)) for k in range(1, rows)]

    xs = [0] + col_internal + [cw]
    ys = [0] + row_internal + [ch]

    cells: List[np.ndarray] = []
    for r in range(rows):
        for c in range(cols):
            cell = content[ys[r] : ys[r + 1], xs[c] : xs[c + 1]]
            if trim_cells:
                cell = _trim_cell(cell)
            cells.append(np.ascontiguousarray(cell))

    return SegmentResult(
        cells=cells,
        mode=mode,
        content_box=(cx0, cy0, cx1, cy1),
        col_cuts=xs,
        row_cuts=ys,
    )


def segment_file(path: PathLike, grid: Tuple[int, int] = (3, 3), trim_cells: bool = True) -> SegmentResult:
    """从文件路径读取并切图。"""
    return segment_image(load_image(path), grid=grid, trim_cells=trim_cells)
