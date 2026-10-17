import math
import trimesh
import numpy as np
from shapely.geometry import MultiPolygon, Polygon, Point, box
from shapely import affinity
from shapely.ops import unary_union
from utils import MeshParams, PlateParams, BorderParams, FeatureParams


def _polygon_to_trimesh(polygon: Polygon, thickness: float) -> trimesh.Trimesh:
    if polygon.is_empty or polygon.area < 1e-10:
        return None
    try:
        mesh = trimesh.creation.extrude_polygon(polygon, height=thickness)
        if mesh is None or len(mesh.faces) == 0:
            return None
        return mesh
    except Exception:
        return None


def _apply_face_colors(mesh: trimesh.Trimesh, rgb: tuple):
    if rgb is None or len(mesh.faces) == 0:
        return None
    try:
        nf = len(mesh.faces)
        colors = np.zeros((nf, 4), dtype=np.uint8)
        colors[:, 0] = rgb[0]
        colors[:, 1] = rgb[1]
        colors[:, 2] = rgb[2]
        colors[:, 3] = 255
        mesh.visual.face_colors = colors
    except Exception:
        return None


def _union_meshes(meshes):
    if not meshes:
        return trimesh.Trimesh()
    if len(meshes) == 1:
        return meshes[0]
    try:
        # manifold 批量并集，比逐个 union 快数倍
        result = trimesh.boolean.union(meshes, engine='manifold')
        if result is not None and len(result.faces) > 0:
            return result
    except Exception:
        pass
    result = meshes[0]
    for i in range(1, len(meshes)):
        try:
            result = result.union(meshes[i], engine='manifold')
        except Exception:
            try:
                result = trimesh.util.concatenate(result, meshes[i])
            except Exception:
                pass
    return result


def _model_footprint(scaled_pairs):
    '''所有图案多边形的并集，即模型最外圈轮廓（mm 坐标）。'''
    geoms = [poly for poly, _rgb in scaled_pairs if not poly.is_empty and poly.area > 1e-08]
    if not geoms:
        return None
    try:
        fp = unary_union(geoms)
    except Exception:
        return None
    if fp.is_empty:
        return None
    return fp


def _split_polygons(geom):
    if geom is None or geom.is_empty:
        return []
    if geom.geom_type == 'Polygon':
        return [geom]
    if geom.geom_type == 'MultiPolygon':
        return [p for p in geom.geoms if not p.is_empty]
    return []


def _solid_footprint(footprint, bridge_mm: float):
    '''把图案线条并集转成"贴合外轮廓的实心区域"：先桥接断线，再填掉所有封闭孔洞。

    对齐 掐丝生成器.html 的 makeSolidBaseMask（closeMask + fillEnclosedAreas）：
    底板/包边的基准必须是实心面，否则"跟随轮廓"只会把线条加粗一圈，
    得到的仍是镂空线条而非实心承托板。
    '''
    if footprint is None or footprint.is_empty:
        return footprint
    geom = footprint
    if bridge_mm > 0:
        try:
            closed = geom.buffer(bridge_mm, quad_segs=8).buffer(-bridge_mm, quad_segs=8)
            if closed.is_valid and not closed.is_empty:
                geom = closed
        except Exception:
            pass
    # 丢弃所有内孔：只保留每个多边形的外环，再并集
    parts = []
    for g in _split_polygons(geom):
        if g.exterior is not None and len(g.exterior.coords) >= 4:
            try:
                parts.append(Polygon(g.exterior))
            except Exception:
                continue
    if not parts:
        return geom
    try:
        solid = unary_union(parts)
    except Exception:
        return geom
    if solid.is_empty:
        return geom
    return solid


def _footprint_bridge_mm(footprint) -> float:
    '''桥接半径：约模型外轮廓短边方向的 4.5%，最小 0.7mm（与 HTML 口径一致）。'''
    minx, miny, maxx, maxy = footprint.bounds
    return max(0.7, 0.045 * min(maxx - minx, maxy - miny))


def _border_polygons(footprint, gap_mm: float, width_mm: float):
    '''在模型最外圈外侧生成一圈环形线条：内边距 footprint gap_mm，线宽 width_mm。

    基准是"实心外轮廓"（桥接+填孔后），因此只对每个图案岛的最外边界围边，
    不会给内部的封闭孔洞或独立小岛各自围一圈。
    先在 2D 层面把所有环并集（相邻小岛的环会重叠，3D 直接并集会在相切处
    产生非流形），再返回合并后的多边形。
    '''
    base = _solid_footprint(footprint, _footprint_bridge_mm(footprint))
    rings = []
    for g in _split_polygons(base):
        try:
            outer = g.buffer(gap_mm + width_mm / 2.0, quad_segs=16)
            if gap_mm <= 0.0:
                # 贴边模式：内边向内缩一点，让环与图案有真实重叠，
                # 避免共面/近共面曲面导致的布尔非流形
                inner = g.buffer(-min(0.02, width_mm / 4.0))
                if inner.is_empty:
                    inner = g
            else:
                inner = g.buffer(gap_mm, quad_segs=16)
            ring = outer.difference(inner)
        except Exception:
            continue
        rings.extend(_split_polygons(ring))
    if not rings:
        return []
    try:
        merged = unary_union(rings)
    except Exception:
        return [r for r in rings if r.area > 1e-06]
    return [r for r in _split_polygons(merged) if r.area > 1e-06]


def _plate_polygon(footprint, plate: PlateParams):
    '''按底板参数计算底板截面（mm 坐标，外沿值已向外延伸）。'''
    if footprint is None or footprint.is_empty:
        return None
    margin = max(plate.margin, 0.0)
    minx, miny, maxx, maxy = footprint.bounds
    cx = (minx + maxx) / 2.0
    cy = (miny + maxy) / 2.0
    try:
        if plate.shape == 'circle':
            if plate.auto_size:
                r = 0.5 * math.hypot(maxx - minx, maxy - miny)
            else:
                r = max(plate.diameter, 1.0) / 2.0
            return Point(cx, cy).buffer(r + margin, quad_segs=64)
        if plate.shape == 'square':
            side = (max(maxx - minx, maxy - miny) if plate.auto_size
                    else max(plate.width, 1.0))
            side += 2.0 * margin
            return box(cx - side / 2.0, cy - side / 2.0, cx + side / 2.0, cy + side / 2.0)
        if plate.shape == 'rectangle':
            if plate.auto_size:
                w, h = maxx - minx, maxy - miny
            else:
                w, h = max(plate.width, 1.0), max(plate.length, 1.0)
            w += 2.0 * margin
            h += 2.0 * margin
            return box(cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0)
        # contour：跟随模型最外圈轮廓向外延伸（基于实心外轮廓，与 HTML 版一致）
        base = _solid_footprint(footprint, _footprint_bridge_mm(footprint))
        parts = []
        for g in _split_polygons(base):
            try:
                b = g.buffer(margin, quad_segs=16)
            except Exception:
                continue
            parts.extend(_split_polygons(b))
        if not parts:
            return None
        return unary_union(parts)
    except Exception:
        return None


def center_mesh_on_xy(mesh: trimesh.Trimesh):
    if len(mesh.vertices) == 0:
        return mesh
    bounds = mesh.bounds
    center_x = (bounds[0, 0] + bounds[1, 0]) / 2
    center_y = (bounds[0, 1] + bounds[1, 1]) / 2
    mesh.vertices[:, 0] -= center_x
    mesh.vertices[:, 1] -= center_y
    mesh.vertices[:, 2] -= bounds[0, 2]
    return mesh


def _snap_to_stl_precision(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    '''把顶点预收敛到 float32（STL 存储精度）并重新合并，
    使内存中的拓扑与导出后的 STL 一致，避免切片软件读到开放边。'''
    try:
        v32 = mesh.vertices.astype(np.float32).astype(np.float64)
        if not np.array_equal(v32, mesh.vertices):
            mesh.vertices = v32
        mesh.merge_vertices()
        mesh.remove_unreferenced_vertices()
    except Exception:
        pass
    return mesh


def _pymeshlab_repair(mesh: trimesh.Trimesh):
    try:
        from mesh_ops import auto_repair
        repaired = auto_repair(mesh)
        if repaired is not None and len(repaired.faces) > 0:
            return repaired
    except Exception:
        pass
    return mesh


def repair_mesh(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    try:
        mesh.merge_vertices()
    except Exception:
        pass
    try:
        mesh.remove_degenerate_faces()
    except Exception:
        pass
    try:
        mesh.fill_holes()
    except Exception:
        pass
    try:
        trimesh.repair.fix_normals(mesh)
    except Exception:
        pass
    try:
        mesh.remove_unreferenced_vertices()
    except Exception:
        pass
    return mesh


def generate_stl(
    polygons: list,
    colors: list,
    mesh_params: MeshParams,
    bounds_mm: tuple,
    progress_cb=None,
    features: FeatureParams = None,
) -> trimesh.Trimesh:
    '''
    Generate STL from polygons.
    progress_cb: optional callback(step_name, percent) for progress reporting.
    features: optional FeatureParams — 底板与包边（None 表示不启用）。
    '''

    def _progress(step, pct):
        if progress_cb:
            progress_cb(step, pct)

    mm_w, mm_h = bounds_mm
    if not polygons:
        return trimesh.Trimesh()
    _progress('缩放多边形', 92)
    scaled_pairs = []
    for i, poly in enumerate(polygons):
        try:
            sp = affinity.scale(poly, xfact=mm_w, yfact=mm_h, origin=(0, 0))
            rgb = colors[i] if i < len(colors) else (40, 40, 40)
            scaled_pairs.append((sp, rgb))
        except Exception:
            continue
    if not scaled_pairs:
        return trimesh.Trimesh()
    _progress('挤出3D网格', 95)
    meshes = []
    for poly, rgb in scaled_pairs:
        if poly.is_empty or poly.area < 1e-08:
            continue
        m = _polygon_to_trimesh(poly, mesh_params.thickness)
        if m is None:
            continue
        if not len(m.faces) > 0:
            continue
        _apply_face_colors(m, rgb)
        meshes.append(m)
    if not meshes:
        return trimesh.Trimesh()
    # ---- 底板与包边：并入同一份 STL ----
    if features is not None:
        footprint = _model_footprint(scaled_pairs)
        if footprint is not None:
            if features.border.enabled:
                _progress('生成包边', 94)
                line_w = max(features.line_width, 0.2)
                gap = max(features.border.gap, 0.0)
                for ring in _border_polygons(footprint, gap, line_w):
                    rm = _polygon_to_trimesh(ring, mesh_params.thickness)
                    if rm is None or not len(rm.faces) > 0:
                        continue
                    _apply_face_colors(rm, (40, 40, 40))
                    meshes.append(rm)
            if features.plate.enabled:
                _progress('生成底板', 96)
                plate_h = max(features.plate.height, 0.2)
                for pp in _split_polygons(_plate_polygon(footprint, features.plate)):
                    if pp.is_empty or pp.area < 1e-06:
                        continue
                    pmm = _polygon_to_trimesh(pp, plate_h)
                    if pmm is None or not len(pmm.faces) > 0:
                        continue
                    pmm.apply_translation([0, 0, -plate_h])
                    _apply_face_colors(pmm, (128, 128, 128))
                    meshes.append(pmm)
    if len(meshes) == 1:
        mesh = meshes[0]
    else:
        _progress('合并网格', 97)
        mesh = _union_meshes(meshes)
    _progress('修复网格', 99)
    mesh = center_mesh_on_xy(mesh)
    mesh = repair_mesh(mesh)
    # 先收敛到 STL float32 精度，暴露潜在退化拓扑；不水密时用 pymeshlab 兜底
    mesh = _snap_to_stl_precision(mesh)
    if not mesh.is_watertight:
        mesh = _pymeshlab_repair(mesh)
        mesh = _snap_to_stl_precision(mesh)
    return mesh
