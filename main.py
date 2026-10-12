import sys
import os
import traceback

os.environ['QT_OPENGL'] = 'desktop'
os.environ['QSG_RENDER_LOOP'] = 'basic'

from PyQt6.QtGui import QSurfaceFormat

fmt = QSurfaceFormat()
fmt.setDepthBufferSize(24)
QSurfaceFormat.setDefaultFormat(fmt)

from PyQt6.QtWidgets import (QApplication, QMessageBox, QDialog, QVBoxLayout,
                             QTextEdit, QPushButton, QLabel, QWidget,
                             QProgressBar)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication, QIcon, QPixmap


def resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), relative_path)


def _show_error_dialog(title, msg):
    try:
        dlg = QDialog()
        dlg.setWindowTitle(title)
        dlg.setMinimumWidth(500)
        dlg.setMinimumHeight(300)
        layout = QVBoxLayout(dlg)
        lbl = QLabel(f'<b>{title}</b>')
        layout.addWidget(lbl)
        te = QTextEdit()
        te.setPlainText(msg)
        te.setReadOnly(True)
        te.selectAll()
        layout.addWidget(te)
        btn = QPushButton('关闭')
        btn.clicked.connect(dlg.close)
        layout.addWidget(btn)
        dlg.exec()
    except Exception:
        pass


# 打包成 exe 后没有控制台，未捕获异常必须弹窗给用户看，
# 否则程序会静默退出，用户只看到「打不开」。
def _global_exception_hook(exc_type, exc_value, exc_tb):
    lines = traceback.format_exception(exc_type, exc_value, exc_tb)
    msg = ''.join(lines)
    print(msg, file=sys.stderr, flush=True)
    _show_error_dialog('错误', f'{exc_type.__name__}: {exc_value}\n\n{msg}')


# ---------------------------------------------------------------------------
# 启动页：进度条 + 当前加载阶段文字
# 视觉规范同 掐丝生成器.html（浅灰底 #f2f4f9 / 主色 #4f6df5）
# ---------------------------------------------------------------------------
class SplashScreen(QWidget):
    def __init__(self, icon_path=None, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool)
        self.setObjectName('SplashRoot')
        self.setFixedSize(420, 320)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 40, 36, 32)
        layout.setSpacing(8)
        if icon_path and os.path.exists(icon_path):
            pm = QPixmap(icon_path)
            if not pm.isNull():
                icon_lbl = QLabel()
                icon_lbl.setPixmap(pm.scaled(
                    72, 72,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation))
                icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                icon_lbl.setStyleSheet(
                    'border-radius: 12px; border: 1px solid rgba(27,36,55,0.12);'
                    ' background: #ffffff; padding: 4px;')
                layout.addWidget(icon_lbl)
        title = QLabel('9号造物')
        title.setObjectName('SplashTitle')
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        subtitle = QLabel('STL 掐丝转换工具')
        subtitle.setObjectName('SplashSubtitle')
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)
        layout.addStretch()
        self._bar = QProgressBar()
        self._bar.setObjectName('SplashBar')
        self._bar.setRange(0, 100)
        self._bar.setValue(0)
        layout.addWidget(self._bar)
        self._stage_lbl = QLabel('正在启动…')
        self._stage_lbl.setObjectName('SplashStage')
        self._stage_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._stage_lbl)
        self._center_on_screen()

    def _center_on_screen(self):
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(
            geo.center().x() - self.width() // 2,
            geo.center().y() - self.height() // 2)

    def set_stage(self, text, pct):
        self._stage_lbl.setText(text)
        self._bar.setValue(pct)


def main():
    sys.excepthook = _global_exception_hook
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_UseDesktopOpenGL)
    app = QApplication(sys.argv)
    app.setApplicationName('9号造物STL转换工具')
    app.setOrganizationName('9号造物')

    icon_path = resource_path('resources/app_icon.png')
    if os.path.exists(icon_path):
        pixmap = QPixmap(icon_path)
        if not pixmap.isNull():
            app.setWindowIcon(QIcon(pixmap))

    style_path = resource_path('gui/styles.qss')
    if os.path.exists(style_path):
        try:
            with open(style_path, 'r', encoding='utf-8') as f:
                qss = f.read()
            # QSS 中 url(resources/...) 按当前工作目录解析，打包成 exe 后会失效；
            # 统一替换为基于本程序资源目录的绝对路径（正斜杠，Qt 要求）
            res_dir = os.path.dirname(resource_path('gui/styles.qss'))
            res_dir = os.path.dirname(os.path.abspath(res_dir)).replace('\\', '/')
            qss = qss.replace('url(resources/', f'url({res_dir}/resources/')
            app.setStyleSheet(qss)
        except Exception:
            pass

    # 启动页先行：低配机器加载 cv2/trimesh 较慢，给用户明确反馈
    splash = SplashScreen(icon_path)
    splash.show()
    app.processEvents()

    import importlib
    stages = [
        (15, '加载界面框架…', None),
        (30, '加载图像处理引擎…', 'cv2'),
        (50, '加载三维网格引擎…', 'trimesh'),
        (70, '加载界面组件…', 'gui.image_panel'),
        (85, '初始化主窗口…', 'gui.main_window'),
    ]
    for pct, text, mod in stages:
        splash.set_stage(text, pct)
        app.processEvents()
        if mod is not None:
            importlib.import_module(mod)
        app.processEvents()

    splash.set_stage('启动完成', 100)
    app.processEvents()

    from gui.main_window import MainWindow
    window = MainWindow()
    window.show()
    splash.close()
    splash.deleteLater()

    # 每次启动弹出「找到我」：社媒直链 + 微信收款码 + 免费声明
    from gui.findme_dialog import FindMeDialog
    FindMeDialog(window).exec()

    sys.exit(app.exec())


if __name__ == '__main__':
    main()
