import numpy as np
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ImageParams:  # 原 utils.py:6
    mode: str = 'lineart'
    threshold: int = 0
    invert: bool = True
    canny_low: int = 50
    canny_high: int = 150
    close_kernel: int = 3
    dilate_kernel: int = 1
    line_width: float = 1.5
    smoothing: int = 2
    scale_percent: float = 30.0


@dataclass
class MeshParams:  # 原 utils.py:20
    thickness: float = 2.0
    base_plate: bool = False
    base_thickness: float = 1.0
    dpi: int = 96


@dataclass
class PlateParams:
    '''底板参数：沿模型最外圈轮廓（或指定形状）向下拉伸的实心底板。'''
    enabled: bool = False
    height: float = 2.0          # 向下拉伸高度 mm
    margin: float = 2.0          # 外沿值：轮廓向外延伸 mm
    shape: str = 'contour'       # contour=跟随轮廓 | circle | square | rectangle
    auto_size: bool = True       # True=按模型自动；False=用户手动设置尺寸
    diameter: float = 60.0       # 圆形直径 mm（手动）
    width: float = 60.0          # 方形边长 / 长方形宽 mm（手动）
    length: float = 80.0         # 长方形长 mm（手动）


@dataclass
class BorderParams:
    '''包边参数：沿最外圈图案线条外侧再生成一圈与图案相同的凸起线条。'''
    enabled: bool = False
    gap: float = 1.0             # 与最外圈图案线条的间距 mm；线宽与图案线宽相同


@dataclass
class FeatureParams:
    '''底板 + 包边的组合参数，随生成请求传入 generate_stl。'''
    line_width: float = 1.5      # 图案线宽 mm，包边线宽与其相同
    plate: PlateParams = field(default_factory=PlateParams)
    border: BorderParams = field(default_factory=BorderParams)


@dataclass
class SimplifyParams:  # 原 utils.py:28
    target_percent: float = 50.0
    preserve_boundary: bool = True
    quality_threshold: float = 0.5


def px_to_mm(px: float, dpi: int = 96) -> float:  # 原 utils.py:35
    return px * 25.4 / dpi


def mm_to_px(mm: float, dpi: int = 96) -> float:  # 原 utils.py:39
    return mm * dpi / 25.4


def numpy_to_qimage(array: np.ndarray) -> 'QImage':  # 原 utils.py:43
    from PyQt6.QtGui import QImage
    h, w = array.shape[:2]
    if w <= 0 or h <= 0:
        return QImage(1, 1, QImage.Format.Format_Grayscale8)
    if array.ndim == 2:
        arr = np.ascontiguousarray(array, dtype=np.uint8)
        qimg = QImage(arr.data, w, h, w, QImage.Format.Format_Grayscale8)
        return qimg.copy()
    if array.ndim == 3:
        ch = array.shape[2]
        if ch == 3:
            arr = np.ascontiguousarray(array[:, :, ::-1], dtype=np.uint8)
            qimg = QImage(arr.data, w, h, w * 3, QImage.Format.Format_RGB888)
            return qimg.copy()
        if ch == 4:
            arr = np.ascontiguousarray(array[:, :, [2, 1, 0, 3]], dtype=np.uint8)
            qimg = QImage(arr.data, w, h, w * 4, QImage.Format.Format_RGBA8888)
            return qimg.copy()
    return QImage(1, 1, QImage.Format.Format_Grayscale8)
