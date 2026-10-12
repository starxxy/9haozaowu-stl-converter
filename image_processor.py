import cv2
import numpy as np
from shapely.geometry import Polygon, MultiPolygon
from shapely import affinity
from shapely.ops import unary_union
from utils import ImageParams, px_to_mm, mm_to_px


def load_image(path: str):
    with open(path, 'rb') as f:
        data = np.frombuffer(f.read(), dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f'Cannot load image: {path}')
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return img, gray


def binarize(gray: np.ndarray, threshold: int = 0, invert: bool = True) -> np.ndarray:
    if threshold <= 0:
        binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 21, 5)
    else:
        _, binary = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)
    if invert:
        binary = 255 - binary
    return binary


def adaptive_binarize(gray: np.ndarray, block_size: int = 21, c: int = 5) -> np.ndarray:
    if block_size % 2 == 0:
        block_size += 1
    return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, block_size, c)


def detect_edges(gray: np.ndarray, low: int = 50, high: int = 150) -> np.ndarray:
    blurred = cv2.bilateralFilter(gray, 9, 75, 75)
    edges = cv2.Canny(blurred, low, high)
    return edges


def enhance_edges(edges: np.ndarray, close_kernel: int = 3, dilate_kernel: int = 1) -> np.ndarray:
    ck = close_kernel
    if ck > 0:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ck, ck))
        edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)
    dk = dilate_kernel
    if dk > 0:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dk, dk))
        edges = cv2.dilate(edges, kernel, iterations=1)
    return edges


def photo_to_lineart(gray: np.ndarray, params: ImageParams) -> np.ndarray:
    edges = detect_edges(gray, params.canny_low, params.canny_high)
    edges = enhance_edges(edges, params.close_kernel, params.dilate_kernel)
    binary = adaptive_binarize(edges)
    if params.invert:
        binary = 255 - binary
    return binary


def _resize_if_large(gray: np.ndarray, max_dim: int = 1600):
    h, w = gray.shape
    if max(h, w) <= max_dim:
        return gray, 1.0
    scale = max_dim / max(h, w)
    new_w = int(w * scale)
    new_h = int(h * scale)
    resized = cv2.resize(gray, (new_w, new_h), interpolation=cv2.INTER_AREA)
    return resized, scale


def _chaikin_ring(pts: np.ndarray, iterations: int = 2) -> np.ndarray:
    '''对开放点列做 Chaikin 切角平滑（closed=False 时保留端点）。'''
    pts = np.asarray(pts, dtype=np.float64)
    if len(pts) < 3:
        return pts
    for _ in range(iterations):
        nxt = np.roll(pts, -1, axis=0)
        q = 0.75 * pts + 0.25 * nxt
        r = 0.25 * pts + 0.75 * nxt
        out = np.empty((len(pts) * 2, 2), dtype=np.float64)
        out[0::2] = q
        out[1::2] = r
        pts = out
    return pts


def _smooth_ring_coords(coords, iterations: int = 2):
    '''平滑一条闭合环（首尾点相同），返回新的闭合坐标列表。

    Chaikin 和 shapely 并集会产生纳米级微段，导出 STL(float32) 时相邻顶点
    会坍缩成退化面，这里按最小段长去重（5e-5 归一化单位 ≈ 数微米）。
    '''
    pts = np.asarray(coords[:-1], dtype=np.float64)
    if len(pts) < 3:
        return list(coords)
    sm = _chaikin_ring(pts, iterations)
    keep = [sm[0]]
    min_d2 = 5e-05 ** 2
    for p in sm[1:]:
        d = p - keep[-1]
        if d[0] * d[0] + d[1] * d[1] >= min_d2:
            keep.append(p)
    d = keep[0] - keep[-1]
    if len(keep) > 3 and d[0] * d[0] + d[1] * d[1] < min_d2:
        keep.pop()
    sm = np.asarray(keep, dtype=np.float64)
    sm = np.vstack([sm, sm[:1]])
    return sm.tolist()


def smooth_polygon(poly: Polygon, iterations: int = 2, max_pts: int = 2400):
    '''Chaikin 平滑多边形外环和内环，消除像素阶梯锯齿；点数超限时轻量抽稀。'''
    if poly is None or poly.is_empty:
        return poly
    try:
        ext = _smooth_ring_coords(poly.exterior.coords, iterations)
        ints = [_smooth_ring_coords(r.coords, iterations) for r in poly.interiors]
        out = Polygon(ext, ints)
        if not out.is_valid:
            out = out.buffer(0)
        if out.is_empty:
            return poly
        if out.geom_type == 'MultiPolygon':
            out = max(out.geoms, key=lambda p: p.area)
        if len(out.exterior.coords) > max_pts:
            out = out.simplify(0.00025, preserve_topology=True)
            if out.is_empty or out.geom_type != 'Polygon':
                return poly
        return out
    except Exception:
        return poly


def _build_polygons_from_contours(contours, hierarchy, w_res, h_res):
    """Build polygons with holes using Polygon(exterior, [interiors]) instead of difference."""
    if hierarchy is None or len(contours) == 0:
        return []
    hier = hierarchy[0]
    outer_indices = []
    for i in range(len(contours)):
        if hier[i][3] == -1:
            outer_indices.append(i)
    result_polys = []
    for outer_idx in outer_indices:
        cnt_outer = contours[outer_idx]
        if len(cnt_outer) < 4:
            continue
        pts_outer = cnt_outer.reshape(-1, 2).astype(np.float64)
        try:
            outer_ring = pts_outer.tolist()
            outer_ring.append(outer_ring[0])
            hole_rings = []
            for j in range(len(contours)):
                if hier[j][3] == outer_idx:
                    cnt_hole = contours[j]
                    if len(cnt_hole) < 4:
                        continue
                    pts_hole = cnt_hole.reshape(-1, 2).astype(np.float64)
                    hole_ring = pts_hole.tolist()
                    hole_ring.append(hole_ring[0])
                    hole_rings.append(hole_ring)
            poly = Polygon(outer_ring, hole_rings)
            if not poly.is_valid:
                poly = poly.buffer(0)
            if poly.is_empty or poly.area < 4.0:
                continue
            result_polys.append(poly)
        except Exception:
            try:
                poly = Polygon(pts_outer)
                if not poly.is_valid:
                    poly = poly.buffer(0)
                if not poly.is_empty and poly.area >= 4.0:
                    result_polys.append(poly)
            except Exception:
                continue
    return result_polys


def _extract_colors_vectorized(original_resized, final_polys, w_res, h_res):
    """Vectorized color extraction - sample polygon boundaries using numpy."""
    colors = []
    for poly in final_polys:
        if poly.is_empty:
            colors.append((40, 40, 40))
            continue
        try:
            coords = np.array(poly.exterior.coords)
            n_pts = len(coords)
            step = max(1, n_pts // 20)
            sample_coords = coords[::step]
            sx = np.clip((sample_coords[:, 0] * w_res).astype(int), 0, w_res - 1)
            sy = np.clip(((1.0 - sample_coords[:, 1]) * h_res).astype(int), 0, h_res - 1)
            pixels = original_resized[sy, sx]
            mean_bgr = pixels.mean(axis=0)
            colors.append((int(np.clip(mean_bgr[2], 0, 255)),
                           int(np.clip(mean_bgr[1], 0, 255)),
                           int(np.clip(mean_bgr[0], 0, 255))))
        except Exception:
            colors.append((40, 40, 40))
    return colors


pass
pass


def process_pipeline(image_path: str, image_params: ImageParams, dpi: int = 96, max_dim: int = 1600, progress_cb=None):
    """
    Process image to polygons.
    progress_cb: optional callback(step_name, percent) for progress reporting.
    """
    def _progress(step, pct):
        if progress_cb:
            progress_cb(step, pct)

    _progress('加载图片', 5)
    img, gray = load_image(image_path)
    gray_resized, scale = _resize_if_large(gray, max_dim)
    _progress('二值化处理', 15)
    if image_params.mode == 'photo':
        binary = photo_to_lineart(gray_resized, image_params)
    else:
        binary = binarize(gray_resized, image_params.threshold, image_params.invert)
    smoothing = image_params.smoothing if hasattr(image_params, 'smoothing') else 0
    if smoothing > 0:
        k = smoothing * 2 + 1
        binary = cv2.GaussianBlur(binary, (k, k), 0)
        _, binary = cv2.threshold(binary, 127, 255, cv2.THRESH_BINARY)
    _progress('形态学膨胀', 25)
    line_width_px = max(mm_to_px(image_params.line_width, dpi), 1.0)
    dilate_px = max(int(line_width_px / 2), 0)
    if dilate_px > 0:
        ksize = dilate_px * 2 + 1
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
        binary = cv2.dilate(binary, kernel, iterations=1)
    _progress('提取轮廓', 35)
    h_res, w_res = binary.shape
    contours, hierarchy = cv2.findContours(binary, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_TC89_L1)
    _progress('构建多边形', 45)
    raw_polys = _build_polygons_from_contours(contours, hierarchy, w_res, h_res)
    _progress('过滤背景', 55)
    filtered_polys = []
    for poly in raw_polys:
        if poly.is_empty:
            continue
        poly_norm = affinity.scale(poly, xfact=1.0 / w_res, yfact=1.0 / h_res, origin=(0, 0))
        if is_hole_poly(poly_norm, 0.92):
            continue
        filtered_polys.append(poly_norm)
    if not filtered_polys:
        return img, gray, binary, None, [], [], (0, 0)
    _progress('合并区域', 65)
    try:
        merged = unary_union(filtered_polys)
        if merged.is_empty:
            return img, gray, binary, None, [], [], (0, 0)
        if merged.geom_type == 'MultiPolygon':
            final_polys = [p for p in merged.geoms if not p.is_empty and p.area > 1e-08]
        elif merged.geom_type == 'Polygon':
            final_polys = [merged]
        else:
            final_polys = filtered_polys
    except Exception:
        final_polys = filtered_polys
    _progress('平滑轮廓', 70)
    final_polys = [smooth_polygon(p) for p in final_polys]
    _progress('提取颜色', 75)
    original_resized = cv2.resize(img, (w_res, h_res), interpolation=cv2.INTER_AREA)
    final_colors = _extract_colors_vectorized(original_resized, final_polys, w_res, h_res)
    _progress('计算尺寸', 85)
    h, w = gray.shape
    scale_factor = (image_params.scale_percent if hasattr(image_params, 'scale_percent') else 30.0) / 100.0
    mm_w = px_to_mm(w, dpi) * scale_factor
    mm_h = px_to_mm(h, dpi) * scale_factor
    _progress('图片处理完成', 90)
    return img, gray, binary, None, final_polys, final_colors, (mm_w, mm_h)


def is_hole_poly(poly_norm, threshold=0.92):
    if poly_norm.area > threshold:
        return True
    return False


def preview_lineart(image_path: str, image_params: ImageParams):
    img, gray = load_image(image_path)
    gray_resized, scale = _resize_if_large(gray, 800)
    if image_params.mode == 'photo':
        binary = photo_to_lineart(gray_resized, image_params)
        return gray, binary
    else:
        binary = binarize(gray_resized, image_params.threshold, image_params.invert)
        return gray, binary
