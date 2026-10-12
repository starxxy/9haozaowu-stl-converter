import numpy as np
import trimesh
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtWidgets import QLabel
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtGui import QMouseEvent, QWheelEvent


class Viewport(QOpenGLWidget):
    # 原 gui/viewport.py:9
    def __init__(self, parent=None):
        super().__init__(parent)
        self._meshes = []
        self._vertex_data = None
        self._normal_data = None
        self._color_data = None
        self._wire_vertex_data = None
        self._wire_color_data = None
        self._tri_count = 0
        self._wire_count = 0
        self._rotation_x = 30.0
        self._rotation_z = -45.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._zoom = 1.0
        self._grid_size = 10.0
        self._grid_step = 1.0
        self._last_mouse = QPoint()
        self._vbo_verts = None
        self._vbo_normals = None
        self._vbo_colors = None
        self._vbo_wire_verts = None
        self._vbo_wire_colors = None
        self._gl_loaded = False
        # 空视口引导提示（子控件合成，可靠显示）
        self._hint = QLabel('打开图片 → 点击「生成 STL」\n模型将在这一区域预览', self)
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint.setStyleSheet(
            'color: #8a97ad; font-size: 14px; background: transparent;')
        self._hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._hint.show()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._hint.setGeometry(self.rect())

    # 原 gui/viewport.py:34
    def set_mesh(self, mesh):
        if mesh is None or len(mesh.vertices) == 0:
            self._meshes = []
            self._vertex_data = None
            self._tri_count = 0
        else:
            self._meshes = [mesh]
            self._build_arrays_from_meshes()
        self._fit_view()
        self._hint.setVisible(self._tri_count == 0)
        self.update()

    # 原 gui/viewport.py:45
    def add_imported_mesh(self, mesh):
        if mesh is not None and len(mesh.vertices) > 0:
            self._meshes.append(mesh)
            self._build_arrays_from_meshes()
            self.update()

    # 原 gui/viewport.py:51
    def remove_mesh_at(self, idx):
        if 0 <= idx < len(self._meshes):
            del self._meshes[idx]
            self._build_arrays_from_meshes()
            self.update()

    # 原 gui/viewport.py:57
    def set_meshes(self, meshes):
        self._meshes = [m for m in meshes if m is not None and len(m.vertices) > 0]
        self._build_arrays_from_meshes()
        self.update()

    # 原 gui/viewport.py:62
    def clear_meshes(self):
        self._meshes = []
        self._vertex_data = None
        self._tri_count = 0
        self.update()

    # 原 gui/viewport.py:68
    def _build_arrays_from_meshes(self):
        all_verts = []
        all_normals = []
        all_colors = []
        all_wire_verts = []
        all_wire_colors = []
        default_color = np.array([0.65, 0.82, 0.65, 1.0], dtype=np.float32)
        for mesh in self._meshes:
            try:
                vs = np.asarray(mesh.vertices, dtype=np.float64)
                fs = np.asarray(mesh.faces, dtype=np.uint32)
                if len(fs) == 0:
                    continue
                tri_verts = vs[fs]
                v0 = tri_verts[:, 0]
                v1 = tri_verts[:, 1]
                v2 = tri_verts[:, 2]
                cross = np.cross(v1 - v0, v2 - v0)
                norms = np.linalg.norm(cross, axis=1, keepdims=True)
                norms = np.maximum(norms, 1e-10)
                face_normals = cross / norms
                n_faces = len(fs)
                try:
                    fc = mesh.visual.face_colors
                    if fc is not None and len(fc) == n_faces:
                        face_colors = fc[:, :4].astype(np.float32) / 255.0
                    else:
                        raise ValueError()
                except Exception:
                    face_colors = np.tile(default_color, (n_faces, 1))
                all_verts.append(tri_verts.reshape(-1, 3).astype(np.float32))
                norm_repeated = np.repeat(face_normals, 3, axis=0).astype(np.float32)
                all_normals.append(norm_repeated)
                color_repeated = np.repeat(face_colors, 3, axis=0).astype(np.float32)
                all_colors.append(color_repeated)
                wv = np.empty((n_faces * 6, 3), dtype=np.float32)
                wv[0::6] = v0
                wv[1::6] = v1
                wv[2::6] = v1
                wv[3::6] = v2
                wv[4::6] = v2
                wv[5::6] = v0
                all_wire_verts.append(wv)
                wc = np.full((n_faces * 6, 4), [0.05, 0.05, 0.05, 0.3], dtype=np.float32)
                all_wire_colors.append(wc)
            except Exception:
                continue
        if all_verts:
            self._vertex_data = np.concatenate(all_verts, axis=0)
            self._normal_data = np.concatenate(all_normals, axis=0)
            self._color_data = np.concatenate(all_colors, axis=0)
            self._wire_vertex_data = np.concatenate(all_wire_verts, axis=0)
            self._wire_color_data = np.concatenate(all_wire_colors, axis=0)
            self._tri_count = len(self._vertex_data) // 3
            self._wire_count = len(self._wire_vertex_data) // 2
        else:
            self._vertex_data = None
            self._tri_count = 0
            self._wire_count = 0
        self._vbo_verts = None
        self._vbo_normals = None
        self._vbo_colors = None
        self._vbo_wire_verts = None
        self._vbo_wire_colors = None

    # 原 gui/viewport.py:142
    def _fit_view(self):
        if not self._meshes:
            return
        try:
            all_bounds = []
            for m in self._meshes:
                if len(m.vertices) > 0:
                    all_bounds.append(m.bounds)
            if not all_bounds:
                return
            mins = np.min([b[0] for b in all_bounds], axis=0)
            maxs = np.max([b[1] for b in all_bounds], axis=0)
            diag = np.linalg.norm(maxs - mins)
            self._zoom = 2.0 / max(diag, 0.001)
            center = (mins + maxs) / 2
            self._pan_x = -center[0]
            self._pan_y = -center[1]
            extent_x = maxs[0] - mins[0]
            extent_y = maxs[1] - mins[1]
            max_extent = max(extent_x, extent_y, 1.0)
            grid_extent = max_extent * 1.5
            nice_steps = [0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0]
            step = nice_steps[0]
            for s in nice_steps:
                if grid_extent / s <= 20:
                    step = s
                    break
            self._grid_size = grid_extent
            self._grid_step = step
        except Exception:
            return

    # 原 gui/viewport.py:175
    def initializeGL(self):
        try:
            from OpenGL.GL import (glClearColor, glEnable, glClearDepth, glDepthFunc,
                GL_DEPTH_TEST, GL_CULL_FACE, GL_LESS, GL_BLEND, glBlendFunc,
                GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_LIGHTING, GL_LIGHT0,
                GL_POSITION, GL_DIFFUSE, GL_AMBIENT, GL_LIGHT_MODEL_TWO_SIDE,
                GL_LIGHT_MODEL_AMBIENT, glLightfv, glLightModelfv, GL_SPECULAR,
                glColorMaterial, GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE,
                GL_COLOR_MATERIAL)
            glClearColor(0.933, 0.945, 0.969, 1.0)  # #eef1f7 与主界面背景一致
            glClearDepth(1.0)
            glEnable(GL_DEPTH_TEST)
            glDepthFunc(GL_LESS)
            glEnable(GL_CULL_FACE)
            glEnable(GL_BLEND)
            glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
            glEnable(GL_LIGHTING)
            glEnable(GL_LIGHT0)
            glLightfv(GL_LIGHT0, GL_POSITION, [1.0, 1.0, 1.0, 0.0])
            glLightfv(GL_LIGHT0, GL_DIFFUSE, [0.8, 0.8, 0.8, 1.0])
            glLightfv(GL_LIGHT0, GL_AMBIENT, [0.3, 0.3, 0.3, 1.0])
            glLightfv(GL_LIGHT0, GL_SPECULAR, [0.3, 0.3, 0.3, 1.0])
            glLightModelfv(GL_LIGHT_MODEL_TWO_SIDE, [1.0])
            glLightModelfv(GL_LIGHT_MODEL_AMBIENT, [0.3, 0.3, 0.3, 1.0])
            glEnable(GL_COLOR_MATERIAL)
            glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
            self._gl_loaded = True
        except Exception:
            self._gl_loaded = False
            return

    # 原 gui/viewport.py:208
    def resizeGL(self, w, h):
        try:
            from OpenGL.GL import (GL_PROJECTION, GL_MODELVIEW, glViewport,
                glMatrixMode, glLoadIdentity, glOrtho)
            glViewport(0, 0, w, h)
            glMatrixMode(GL_PROJECTION)
            glLoadIdentity()
            aspect = w / max(h, 1)
            dist = 5.0
            glOrtho(-aspect * dist, aspect * dist, -dist, dist, -100, 100)
            glMatrixMode(GL_MODELVIEW)
        except Exception:
            return

    # 原 gui/viewport.py:224
    def paintGL(self):
        if not self._gl_loaded:
            return
        try:
            from OpenGL.GL import (glClear, GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT,
                glMatrixMode, GL_MODELVIEW, glLoadIdentity, glScalef, glTranslatef,
                glRotatef, glColorPointer, glNormalPointer, glVertexPointer,
                glEnableClientState, glDisableClientState, GL_VERTEX_ARRAY,
                GL_NORMAL_ARRAY, GL_COLOR_ARRAY, GL_TRIANGLES, GL_LINES, GL_FLOAT,
                GL_UNSIGNED_BYTE, glDrawArrays, GL_DEPTH_TEST, glDisable, glEnable,
                GL_LIGHTING)
            from OpenGL.arrays import vbo
            glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
            glMatrixMode(GL_MODELVIEW)
            glLoadIdentity()
            glScalef(self._zoom, self._zoom, self._zoom)
            glTranslatef(self._pan_x, self._pan_y, 0)
            glRotatef(self._rotation_x, 1, 0, 0)
            glRotatef(self._rotation_z, 0, 0, 1)
            self._draw_grid_gl()
            if self._vertex_data is not None and self._tri_count > 0:
                verts_flat = np.ascontiguousarray(self._vertex_data, dtype=np.float32)
                norms_flat = np.ascontiguousarray(self._normal_data, dtype=np.float32)
                colors_flat = np.ascontiguousarray(self._color_data, dtype=np.float32)
                glEnableClientState(GL_VERTEX_ARRAY)
                glEnableClientState(GL_NORMAL_ARRAY)
                glEnableClientState(GL_COLOR_ARRAY)
                glVertexPointer(3, GL_FLOAT, 0, verts_flat)
                glNormalPointer(GL_FLOAT, 0, norms_flat)
                glColorPointer(4, GL_FLOAT, 0, colors_flat)
                glDrawArrays(GL_TRIANGLES, 0, len(verts_flat))
                glDisableClientState(GL_COLOR_ARRAY)
                glDisableClientState(GL_NORMAL_ARRAY)
                glDisableClientState(GL_VERTEX_ARRAY)
                glDisable(GL_LIGHTING)
                glDisable(GL_DEPTH_TEST)
                wire_verts = np.ascontiguousarray(self._wire_vertex_data, dtype=np.float32)
                wire_colors = np.ascontiguousarray(self._wire_color_data, dtype=np.float32)
                glEnableClientState(GL_VERTEX_ARRAY)
                glEnableClientState(GL_COLOR_ARRAY)
                glVertexPointer(3, GL_FLOAT, 0, wire_verts)
                glColorPointer(4, GL_FLOAT, 0, wire_colors)
                glDrawArrays(GL_LINES, 0, len(wire_verts))
                glDisableClientState(GL_COLOR_ARRAY)
                glDisableClientState(GL_VERTEX_ARRAY)
                glEnable(GL_DEPTH_TEST)
                glEnable(GL_LIGHTING)
        except Exception as e:
            import os
            if os.environ.get('VIEWPORT_DEBUG'):
                print('paintGL error:', e, flush=True)
            return

    # 原 gui/viewport.py:294
    def _draw_grid_gl(self):
        try:
            from OpenGL.GL import (glColor4f, glBegin, glEnd, glVertex3f, GL_LINES,
                GL_DEPTH_TEST, glDisable, glEnable, GL_LIGHTING)
            glDisable(GL_LIGHTING)
            glDisable(GL_DEPTH_TEST)
            size = self._grid_size
            step = self._grid_step
            glColor4f(0.874, 0.894, 0.933, 1.0)  # 次要网格线（不透明，避免合成叠淡）
            glBegin(GL_LINES)
            n = int(size / step)
            for i in range(-n, n + 1):
                v = i * step
                glVertex3f(v, -size, 0)
                glVertex3f(v, size, 0)
                glVertex3f(-size, v, 0)
                glVertex3f(size, v, 0)
            glEnd()
            glColor4f(0.788, 0.820, 0.886, 1.0)  # 主轴线（不透明）
            glBegin(GL_LINES)
            glVertex3f(-size, 0, 0)
            glVertex3f(size, 0, 0)
            glVertex3f(0, -size, 0)
            glVertex3f(0, size, 0)
            glEnd()
            glEnable(GL_DEPTH_TEST)
            glEnable(GL_LIGHTING)
        except Exception:
            return

    # 原 gui/viewport.py:330
    def mousePressEvent(self, event):
        self._last_mouse = event.position().toPoint()

    # 原 gui/viewport.py:333
    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        dx = pos.x() - self._last_mouse.x()
        dy = pos.y() - self._last_mouse.y()
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._rotation_z += dx * 0.5
            self._rotation_x += dy * 0.5
            self._rotation_x = max(-89, min(89, self._rotation_x))
        elif event.buttons() & Qt.MouseButton.MiddleButton:
            self._pan_x += dx * 0.01
            self._pan_y -= dy * 0.01
        self._last_mouse = pos
        self.update()

    # 原 gui/viewport.py:347
    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        factor = 1.1 if delta > 0 else 0.9
        self._zoom *= factor
        self.update()
