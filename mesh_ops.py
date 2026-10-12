import trimesh
import numpy as np
from typing import Optional
from utils import SimplifyParams


def auto_repair(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    try:
        import pymeshlab
        ms = pymeshlab.MeshSet()
        ms.add_mesh(pymeshlab.Mesh(vertex_matrix=mesh.vertices.astype(np.float64), face_matrix=mesh.faces.astype(np.uint32)))
        ms.meshing_remove_duplicate_vertices()
        ms.meshing_remove_duplicate_faces()
        try:
            ms.meshing_repair_non_manifold_edges()
        except Exception:
            pass
        try:
            ms.meshing_repair_non_manifold_vertices()
        except Exception:
            pass
        try:
            ms.meshing_close_holes(maxholesize=100)
        except Exception:
            pass
        ms.meshing_repair_non_manifold_edges()
        m = ms.current_mesh()
        repaired = trimesh.Trimesh(vertices=m.vertex_matrix(), faces=m.face_matrix())
        repaired.remove_unreferenced_vertices()
        return repaired
    except ImportError:
        pass
    mesh.remove_duplicate_vertices()
    mesh.remove_degenerate_faces()
    mesh.fill_holes()
    mesh.remove_unreferenced_vertices()
    try:
        trimesh.repair.fix_normals(mesh)
    except Exception:
        pass
    return mesh


def simplify_mesh_percent(mesh: trimesh.Trimesh, params: SimplifyParams) -> trimesh.Trimesh:
    original_faces = len(mesh.faces)
    target_faces = max(int(original_faces * params.target_percent / 100.0), 4)
    try:
        import pymeshlab
        ms = pymeshlab.MeshSet()
        ms.add_mesh(pymeshlab.Mesh(vertex_matrix=mesh.vertices.astype(np.float64), face_matrix=mesh.faces.astype(np.uint32)))
        ms.meshing_decimation_quadric_edge_collapse(targetfacenum=target_faces, preserveboundary=params.preserve_boundary, qualitythr=params.quality_threshold)
        m = ms.current_mesh()
        result = trimesh.Trimesh(vertices=m.vertex_matrix(), faces=m.face_matrix())
        result.remove_unreferenced_vertices()
        return result
    except ImportError:
        pass
    if target_faces < original_faces:
        try:
            from trimesh.simplify import simplify_mesh as trimesh_simplify
            result = trimesh_simplify(mesh, target_faces)
            return result
        except Exception:
            pass
    return mesh


def boolean_union(mesh_a: trimesh.Trimesh, mesh_b: trimesh.Trimesh) -> trimesh.Trimesh:
    try:
        return trimesh.boolean.union([mesh_a, mesh_b], engine='manifold')
    except Exception:
        try:
            return mesh_a.union(mesh_b, engine='manifold')
        except Exception:
            return mesh_a.union(mesh_b)


def boolean_intersection(mesh_a: trimesh.Trimesh, mesh_b: trimesh.Trimesh) -> trimesh.Trimesh:
    return trimesh.boolean.intersection([mesh_a, mesh_b], engine='manifold')


def boolean_difference(mesh_a: trimesh.Trimesh, mesh_b: trimesh.Trimesh) -> trimesh.Trimesh:
    return trimesh.boolean.difference([mesh_a, mesh_b], engine='manifold')


def translate(mesh: trimesh.Trimesh, dx: float, dy: float, dz: float) -> trimesh.Trimesh:
    mesh.vertices[:, 0] += dx
    mesh.vertices[:, 1] += dy
    mesh.vertices[:, 2] += dz
    return mesh


def rotate(mesh: trimesh.Trimesh, rx: float, ry: float, rz: float) -> trimesh.Trimesh:
    if rx != 0:
        rad_x = np.radians(rx)
        rx_mat = np.array([[1, 0, 0], [0, np.cos(rad_x), -np.sin(rad_x)], [0, np.sin(rad_x), np.cos(rad_x)]])
        mesh.vertices[...] = mesh.vertices @ rx_mat.T
    if ry != 0:
        rad_y = np.radians(ry)
        ry_mat = np.array([[np.cos(rad_y), 0, np.sin(rad_y)], [0, 1, 0], [-np.sin(rad_y), 0, np.cos(rad_y)]])
        mesh.vertices[...] = mesh.vertices @ ry_mat.T
    if rz != 0:
        rad_z = np.radians(rz)
        rz_mat = np.array([[np.cos(rad_z), -np.sin(rad_z), 0], [np.sin(rad_z), np.cos(rad_z), 0], [0, 0, 1]])
        mesh.vertices[...] = mesh.vertices @ rz_mat.T
    return mesh


def scale_mesh(mesh: trimesh.Trimesh, sx: float, sy: float, sz: float) -> trimesh.Trimesh:
    mesh.vertices[:, 0] *= sx
    mesh.vertices[:, 1] *= sy
    mesh.vertices[:, 2] *= sz
    return mesh


def uniform_scale(mesh: trimesh.Trimesh, percent: float) -> trimesh.Trimesh:
    factor = percent / 100.0
    return scale_mesh(mesh, factor, factor, factor)


def get_mesh_stats(mesh: trimesh.Trimesh):
    if mesh is None or len(mesh.vertices) == 0:
        return {'vertices': 0, 'faces': 0, 'is_watertight': False, 'bounds': None}
    return {
        'vertices': len(mesh.vertices),
        'faces': len(mesh.faces),
        'is_watertight': mesh.is_watertight,
        'bounds': mesh.bounds.tolist(),
    }
