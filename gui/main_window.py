import os
import sys
import numpy as np
from PyQt6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QSplitter,
                             QStatusBar, QMenu, QFileDialog, QMessageBox,
                             QProgressBar, QApplication)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QAction, QKeySequence, QIcon, QPixmap
from gui.image_panel import ImagePanel
from gui.viewport import Viewport
from mesh_ops import auto_repair, simplify_mesh_percent, get_mesh_stats
from mesh_generator import repair_mesh
from utils import SimplifyParams, MeshParams
from bambu_launcher import open_in_bambu_studio
from gui.findme_dialog import FindMeDialog


# 原 gui/main_window.py:20
def _resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', relative_path)


# 原 gui/main_window.py:26
class GenerateWorker(QThread):
    progress = pyqtSignal(str)
    progress_pct = pyqtSignal(int)
    finished_ok = pyqtSignal(object)
    finished_error = pyqtSignal(str)

    def __init__(self, path, params, dpi, thickness, features=None, parent=None):
        super().__init__(parent)
        self._path = path
        self._params = params
        self._dpi = dpi
        self._thickness = thickness
        self._features = features

    def run(self):
        try:
            from image_processor import process_pipeline
            from mesh_generator import generate_stl

            def on_progress(step, pct):
                self.progress.emit(step)
                self.progress_pct.emit(pct)

            _img, _gray, _binary, _skel, polys, colors, bounds_mm = process_pipeline(
                self._path, self._params, self._dpi, progress_cb=on_progress)
            if not polys:
                self.finished_error.emit('未检测到黑色区域。请确认：\n1. 线稿模式已勾选「反色」\n2. 图片中有黑色线条')
                return
            self.progress.emit(f'检测到 {len(polys)} 个区域，正在生成3D网格...')
            mp = MeshParams(thickness=self._thickness, base_plate=False, dpi=self._dpi)
            mesh = generate_stl(polys, colors, mp, bounds_mm,
                                progress_cb=on_progress, features=self._features)
            if len(mesh.vertices) == 0:
                self.finished_error.emit('网格生成为空，请增大线宽参数重试')
                return
            self.progress.emit('完成，准备渲染...')
            self.progress_pct.emit(100)
            self.finished_ok.emit(mesh)
        except Exception as e:
            import traceback
            self.finished_error.emit(f'{str(e)}\n{traceback.format_exc()}')
            return


# 原 gui/main_window.py:70
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('9号造物STL转换工具')
        icon_path = _resource_path('resources/app_icon.png')
        if os.path.exists(icon_path):
            pixmap = QPixmap(icon_path)
            if not pixmap.isNull():
                self.setWindowIcon(QIcon(pixmap))
        self.setMinimumSize(1100, 680)
        self._current_mesh = None
        self._original_mesh = None
        self._worker = None
        self._setup_ui()
        self._setup_menu()
        self._connect_signals()

    def _setup_ui(self):
        central = QWidget()
        central.setObjectName('CentralRoot')
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        self._image_panel = ImagePanel()
        self._viewport = Viewport()
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(2)
        left = QWidget()
        left.setMinimumWidth(320)
        left.setMaximumWidth(440)
        ll = QHBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self._image_panel)
        splitter.addWidget(left)
        splitter.addWidget(self._viewport)
        splitter.setSizes([360, 740])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        main_layout.addWidget(splitter)
        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._progress_bar = QProgressBar()
        self._progress_bar.setMaximumWidth(240)
        self._progress_bar.setMaximum(0)
        self._progress_bar.setVisible(False)
        self._progress_bar.setTextVisible(False)
        self._status_bar.addPermanentWidget(self._progress_bar)
        self._status_bar.showMessage('就绪 — 打开图片开始')

    def _setup_menu(self):
        mb = self.menuBar()
        fm = mb.addMenu('文件')
        a1 = QAction('打开图片...', self)
        a1.setShortcut(QKeySequence.StandardKey.Open)
        a1.triggered.connect(self._image_panel._on_open_image)
        fm.addAction(a1)
        a2 = QAction('导出STL...', self)
        a2.setShortcut(QKeySequence.StandardKey.Save)
        a2.triggered.connect(self._on_export)
        fm.addAction(a2)
        fm.addSeparator()
        a3 = QAction('退出', self)
        a3.setShortcut('Ctrl+Q')
        a3.triggered.connect(self.close)
        fm.addAction(a3)
        vm = mb.addMenu('视图')
        a4 = QAction('适应视口', self)
        a4.setShortcut('F')
        a4.triggered.connect(lambda: self._viewport._fit_view())
        vm.addAction(a4)
        a5 = QAction('重置视角', self)
        a5.setShortcut('R')
        a5.triggered.connect(self._reset_view)
        vm.addAction(a5)

    def _connect_signals(self):
        self._image_panel.generate_requested.connect(self._on_generate)
        self._image_panel.image_loaded.connect(self._on_image_loaded)
        self._image_panel.repair_requested.connect(self._on_repair)
        self._image_panel.simplify_requested.connect(self._on_operation)
        self._image_panel.export_requested.connect(self._on_export)
        self._image_panel.bambu_requested.connect(self._on_open_bambu)
        self._image_panel.findme_requested.connect(self._show_find_me)

    def _on_image_loaded(self, path):
        self._status_bar.showMessage(f'已加载: {os.path.basename(path)}')

    def _on_generate(self):
        path = self._image_panel.image_path
        if not path:
            return
        if self._worker and self._worker.isRunning():
            return
        params = self._image_panel.params
        dpi = self._image_panel.get_dpi()
        thickness = self._image_panel.get_thickness()
        self._status_bar.showMessage('生成中，请稍候...')
        self._progress_bar.setVisible(True)
        self._progress_bar.setMinimum(0)
        self._progress_bar.setMaximum(100)
        self._progress_bar.setValue(0)
        self._progress_bar.setTextVisible(True)
        self._image_panel.setEnabled(False)
        features = self._image_panel.get_feature_params()
        self._worker = GenerateWorker(path, params, dpi, thickness, features)
        self._worker.progress.connect(self._status_bar.showMessage)
        self._worker.progress_pct.connect(self._progress_bar.setValue)
        self._worker.finished_ok.connect(self._on_generate_done)
        self._worker.finished_error.connect(self._on_generate_error)
        self._worker.start()

    def _on_generate_done(self, mesh):
        self._progress_bar.setVisible(False)
        self._image_panel.setEnabled(True)
        self._worker = None
        if mesh is None or len(mesh.vertices) == 0:
            QMessageBox.warning(self, '结果为空', '未生成有效模型。')
            self._status_bar.showMessage('结果为空')
            return
        self._current_mesh = mesh
        self._original_mesh = mesh
        self._viewport.set_mesh(mesh)
        is_wt = mesh.is_watertight
        vol = 0
        try:
            vol = mesh.volume
        except Exception:
            pass
        self._status_bar.showMessage(
            f'预览就绪 | 顶点:{len(mesh.vertices)} 面:{len(mesh.faces)} 水密:{"是" if is_wt else "否"} 体积:{vol:.1f}mm³ — 确认后点击「导出STL」保存')

    def _on_generate_error(self, msg):
        self._progress_bar.setVisible(False)
        self._image_panel.setEnabled(True)
        self._worker = None
        first = msg.split('\n')[0]
        QMessageBox.critical(self, '生成失败', first)
        self._status_bar.showMessage(f'错误: {first}')

    def _on_repair(self):
        if self._current_mesh is None or len(self._current_mesh.vertices) == 0:
            QMessageBox.information(self, '提示', '请先生成STL模型')
            return
        self._status_bar.showMessage('修复中...')
        try:
            self._current_mesh = auto_repair(self._current_mesh)
            self._viewport.set_mesh(self._current_mesh)
            stats = get_mesh_stats(self._current_mesh)
            self._status_bar.showMessage(
                f'修复完成 | 顶点:{stats["vertices"]} 面:{stats["faces"]} 水密:{"是" if stats["is_watertight"] else "否"}')
        except Exception as e:
            QMessageBox.warning(self, '修复失败', str(e))
            return

    def _on_operation(self, data):
        if self._current_mesh is None or len(self._current_mesh.vertices) == 0:
            QMessageBox.information(self, '提示', '请先生成STL模型')
            return
        if not isinstance(data, dict):
            return
        action = data.get('action')
        if action == 'simplify':
            pct = data.get('percent', 50)
            self._status_bar.showMessage(f'简化中 (保留{pct}%)...')
            try:
                sp = SimplifyParams(target_percent=pct)
                self._current_mesh = simplify_mesh_percent(self._current_mesh, sp)
                self._viewport.set_mesh(self._current_mesh)
                stats = get_mesh_stats(self._current_mesh)
                self._status_bar.showMessage(
                    f'简化完成 | 顶点:{stats["vertices"]} 面:{stats["faces"]}')
            except Exception as e:
                QMessageBox.warning(self, '简化失败', str(e))
                return

    def _on_open_bambu(self):
        if self._current_mesh is None or len(self._current_mesh.vertices) == 0:
            QMessageBox.information(self, '提示', '请先生成STL模型')
            return
        import tempfile
        tmp_dir = tempfile.gettempdir()
        base = 'model'
        if self._image_panel.image_path:
            base = os.path.splitext(os.path.basename(self._image_panel.image_path))[0]
        stl_path = os.path.join(tmp_dir, f'{base}_3d.stl')
        try:
            self._current_mesh.export(stl_path)
        except Exception as e:
            QMessageBox.critical(self, '导出失败', f'临时文件写入失败:\n{e}')
            return
        self._status_bar.showMessage('正在打开拓竹切片软件...')
        ok, info = open_in_bambu_studio(stl_path)
        if ok:
            self._status_bar.showMessage(f'已在 Bambu Studio 中打开 | {os.path.basename(stl_path)}')
            return
        QMessageBox.warning(self, '未找到切片软件', info)
        return

    def _show_find_me(self):
        dlg = FindMeDialog(self)
        dlg.exec()

    def _on_export(self):
        if self._current_mesh is None or len(self._current_mesh.vertices) == 0:
            QMessageBox.information(self, '提示', '请先生成STL模型')
            return
        default_name = 'output.stl'
        if self._image_panel.image_path:
            base = os.path.splitext(os.path.basename(self._image_panel.image_path))[0]
            default_dir = os.path.dirname(self._image_panel.image_path) or '.'
            default_name = os.path.join(default_dir, f'{base}_3d.stl')
        path, _ = QFileDialog.getSaveFileName(self, '导出STL', default_name, 'STL文件 (*.stl)')
        if path:
            try:
                self._current_mesh.export(path)
                mesh = self._current_mesh
                is_wt = mesh.is_watertight
                vol = 0
                try:
                    vol = mesh.volume
                except Exception:
                    pass
                self._status_bar.showMessage(
                    f'已导出: {os.path.basename(path)} | 顶点:{len(mesh.vertices)} 面:{len(mesh.faces)} 水密:{"是" if is_wt else "否"} 体积:{vol:.1f}mm³')
            except Exception as e:
                QMessageBox.critical(self, '导出失败', str(e))
                return

    def _reset_view(self):
        self._viewport._rotation_x = 30.0
        self._viewport._rotation_z = -45.0
        self._viewport._pan_x = 0.0
        self._viewport._pan_y = 0.0
        self._viewport._fit_view()
        self._viewport.update()

    def closeEvent(self, event):
        try:
            if self._worker and self._worker.isRunning():
                self._worker.quit()
                self._worker.wait(3000)
        except Exception:
            pass
        event.accept()
