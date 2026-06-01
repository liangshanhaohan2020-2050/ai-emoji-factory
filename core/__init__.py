"""AI 表情包工厂 - 核心图像处理包。

模块：
- segmenter: 九宫格智能切图引擎（OpenCV 边界识别 + 等分盲切回退）
- exporter:  输出优化（PNG / 正方形 240x240 / <1MB / 自动建文件夹命名）
- pipeline:  组合切图 + 导出的端到端流水线
"""

from .segmenter import SegmentResult, segment_image, segment_file, load_image
from .exporter import export_cells, make_output_dir
from .pipeline import process_file, ProcessReport

__all__ = [
    "SegmentResult",
    "segment_image",
    "segment_file",
    "load_image",
    "export_cells",
    "make_output_dir",
    "process_file",
    "ProcessReport",
]
