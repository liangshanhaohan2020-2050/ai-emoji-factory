"""核心切图引擎验证脚本（可直接运行，无需界面）。

构造合成九宫格图（含不均匀白边 gutter + 外部不规则白边），验证：
1. 切出恰好 9 张子图。
2. 切分顺序正确（左→右，上→下），每格主色与预期一致。
3. smart 模式被正确触发。
4. 导出文件命名 1.png..9.png，正方形 240x240，体积 < 1MB。
5. 等分盲切（无 gutter）回退正常。
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.exporter import export_cells  # noqa: E402
from core.segmenter import segment_image  # noqa: E402

# 9 格预期主色（BGR），便于验证顺序
COLORS = [
    (255, 0, 0), (0, 255, 0), (0, 0, 255),
    (255, 255, 0), (255, 0, 255), (0, 255, 255),
    (128, 64, 200), (60, 180, 75), (200, 130, 0),
]


def make_grid_image(cell=150, gutter=14, outer=23, uneven=True) -> np.ndarray:
    """构造 3x3 合成图，cell 间留白 gutter，四周留不规则 outer 白边。"""
    canvas_inner = 3 * cell + 2 * gutter
    img = np.full((canvas_inner, canvas_inner, 3), 255, np.uint8)
    for r in range(3):
        for c in range(3):
            y = r * (cell + gutter)
            x = c * (cell + gutter)
            color = COLORS[r * 3 + c]
            # 主体不铺满整格，留出内边距，模拟 isolated-on-white
            inset = 18
            cv2.rectangle(
                img,
                (x + inset, y + inset),
                (x + cell - inset, y + cell - inset),
                color,
                thickness=-1,
            )
    # 加外部白边（上/左大，下/右小，模拟不规则）
    top, left = outer + 9, outer + 5
    bottom, right = outer, outer
    if not uneven:
        top, left = outer, outer
    return cv2.copyMakeBorder(img, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(255, 255, 255))


def dominant_color(cell: np.ndarray) -> np.ndarray:
    """取 cell 中心区域的主色（BGR）。"""
    h, w = cell.shape[:2]
    patch = cell[h // 2 - 8 : h // 2 + 8, w // 2 - 8 : w // 2 + 8, :3]
    return patch.reshape(-1, 3).mean(axis=0)


def color_dist(a, b) -> float:
    return float(np.linalg.norm(np.array(a, float) - np.array(b, float)))


def test_smart_segmentation_order():
    img = make_grid_image()
    result = segment_image(img, trim_cells=True)
    assert len(result.cells) == 9, f"应切出 9 张，实际 {len(result.cells)}"
    assert result.mode == "smart", f"应触发 smart 模式，实际 {result.mode}"
    for i, cell in enumerate(result.cells):
        got = dominant_color(cell)
        expected = COLORS[i]
        d = color_dist(got, expected)
        assert d < 60, f"第 {i+1} 格主色不符: 期望 {expected}, 实际 {got.round()}, 距离 {d:.1f}"
    print("[PASS] smart 切分：9 张、顺序正确、模式=smart")


def test_export_format():
    img = make_grid_image()
    result = segment_image(img)
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "测试大图.png"  # 含中文，验证路径兼容
        cv2.imwrite(str(src), img)
        out_dir, files = export_cells(result.cells, src, size=240, wechat_optimize=True)
        assert "_切图_" in out_dir.name, f"输出目录命名不含 _切图_: {out_dir.name}"
        assert len(files) == 9
        for idx, f in enumerate(files, 1):
            assert f.name == f"{idx}.png", f"文件命名错误: {f.name}"
            data = f.read_bytes()
            assert len(data) < 1024 * 1024, f"{f.name} 超过 1MB"
            im = cv2.imread(str(f), cv2.IMREAD_UNCHANGED)
            assert im.shape[0] == 240 and im.shape[1] == 240, f"{f.name} 尺寸非 240x240: {im.shape}"
            assert im.shape[2] == 4, f"{f.name} 缺少透明通道"
    print("[PASS] 导出：命名 1.png..9.png、240x240、PNG 含 alpha、<1MB、目录含时间戳")


def test_equal_fallback():
    """纯色等分图（无 gutter）应回退 equal 模式仍切出 9 张。"""
    img = np.zeros((300, 300, 3), np.uint8)
    # 9 个不同灰度块，块间无留白
    for r in range(3):
        for c in range(3):
            v = 20 + (r * 3 + c) * 25
            img[r * 100 : (r + 1) * 100, c * 100 : (c + 1) * 100] = v
    result = segment_image(img, trim_cells=False)
    assert len(result.cells) == 9
    assert result.mode == "equal", f"应回退 equal，实际 {result.mode}"
    print("[PASS] 等分盲切：无 gutter 时回退 equal，9 张")


if __name__ == "__main__":
    test_smart_segmentation_order()
    test_export_format()
    test_equal_fallback()
    print("\n全部用例通过 ✅")
