import os
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel, QPushButton,
    QSlider, QSpinBox, QDoubleSpinBox, QRadioButton, QCheckBox, QFileDialog,
    QMessageBox, QScrollArea, QFormLayout, QFrame, QApplication, QComboBox,
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QPixmap, QFont
import numpy as np
import cv2
from utils import ImageParams, PlateParams, BorderParams, FeatureParams, numpy_to_qimage
from gui.stepper import StepSpinBox, StepDoubleSpinBox


def _brand_icon_path():
    here = os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(here, '..', 'resources', 'app_icon.png')
    return p if os.path.exists(p) else None


# AI 线稿提示词：用户复制到即梦/豆包/ChatGPT 等，上传图片即可得到适合 3D 打印的黑白线稿
AI_LINEART_PROMPT = (
    '请把这张图片重新绘制成适合制作掐丝珐琅（景泰蓝）的黑白工艺线稿：\n'
    '1. 只保留主体轮廓和主要结构线，并做工艺化简化：删掉小碎线、细小孔洞和过密纹样，'
    '每个区域要大而完整，方便后续掐丝和点蓝；\n'
    '2. 纯白背景 + 纯黑线条，高对比度；不要彩色、不要灰色、不要渐变、不要阴影、'
    '不要纹理、不要水墨晕染；\n'
    '3. 所有线条必须连续、闭合、不断开：每个需要填色的区域都要被黑线完整围住，'
    '形成封闭的「掐丝格」，不能有缺口；\n'
    '4. 线条粗细均匀（约 3–6 像素），圆润流畅，转角圆滑、无毛边；相邻线条互不粘连，'
    '也不要出现大面积实心黑块；\n'
    '5. 线条风格参考传统掐丝珐琅线稿：以曲线为主、装饰性强、图案化，'
    '不要写实素描笔触；\n'
    '6. 画面居中，四周留出空白边距，整体适合放进圆角矩形底板；\n'
    '7. 不要文字、不要水印、不要签名、不要背景杂物。\n'
    '输出：一张清晰的高分辨率 PNG 黑白线稿图。'
)


# 原 gui/image_panel.py:166
class ImagePanel(QWidget):
    params_changed = pyqtSignal(object)
    image_loaded = pyqtSignal(str)
    generate_requested = pyqtSignal()
    repair_requested = pyqtSignal()
    simplify_requested = pyqtSignal(object)
    export_requested = pyqtSignal()
    bambu_requested = pyqtSignal()
    findme_requested = pyqtSignal()

    # 原 gui/image_panel.py:175
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('SidePanel')
        self._params = ImageParams()
        self._image_path = None
        self._debounce = QTimer()
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(300)
        self._debounce.timeout.connect(self._emit_params)
        self._setup_ui()

    # 原 gui/image_panel.py:186
    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)
        brand_row = QHBoxLayout()
        brand_row.setSpacing(12)
        icon_path = _brand_icon_path()
        if icon_path:
            brand_icon = QLabel()
            brand_icon.setFixedSize(44, 44)
            pm = QPixmap(icon_path)
            if not pm.isNull():
                brand_icon.setPixmap(pm.scaled(
                    44, 44,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation))
                brand_icon.setStyleSheet(
                    'border-radius: 8px; border: 1px solid rgba(27,36,55,0.12); background: #ffffff;')
            brand_row.addWidget(brand_icon)
        brand_texts = QVBoxLayout()
        brand_texts.setSpacing(3)
        brand_title = QLabel('9号造物')
        brand_title.setObjectName('BrandTitle')
        brand_texts.addWidget(brand_title)
        brand_subtitle = QLabel('STL 掐丝转换工具')
        brand_subtitle.setObjectName('BrandSubtitle')
        brand_texts.addWidget(brand_subtitle)
        brand_row.addLayout(brand_texts)
        brand_row.addStretch()
        layout.addLayout(brand_row)
        btn_open = QPushButton('📂  选择图片')
        btn_open.setObjectName('btnOpen')
        btn_open.setMinimumHeight(40)
        btn_open.clicked.connect(self._on_open_image)
        layout.addWidget(btn_open)

        # ---- AI 出图助手卡片 ----
        ai_card = QFrame()
        ai_card.setObjectName('AiCard')
        ai_l = QVBoxLayout(ai_card)
        ai_l.setContentsMargins(12, 10, 12, 10)
        ai_l.setSpacing(6)
        ai_title = QLabel('✨ AI 出图助手')
        ai_title.setObjectName('AiCardTitle')
        ai_l.addWidget(ai_title)
        ai_desc = QLabel('没有合适的黑白线稿？把下面提示词复制给任意 AI，'
                         '上传你的图片，一句话生成适合 3D 打印的黑白线稿：')
        ai_desc.setObjectName('AiTip')
        ai_desc.setWordWrap(True)
        ai_l.addWidget(ai_desc)
        self._btn_copy_prompt = QPushButton('📋  一键复制线稿提示词')
        self._btn_copy_prompt.setObjectName('btnSecondary')
        self._btn_copy_prompt.setToolTip('复制后到下方任一 AI 网站粘贴并发送，再上传图片即可')
        self._btn_copy_prompt.clicked.connect(self._on_copy_prompt)
        ai_l.addWidget(self._btn_copy_prompt)
        _a = 'style="color: #4f6df5; text-decoration: none;"'
        ai_links = QLabel(
            f'<a {_a} href="https://jimeng.jianying.com/">即梦</a>&nbsp;&nbsp;'
            f'<a {_a} href="https://www.doubao.com/">豆包</a>&nbsp;&nbsp;'
            f'<a {_a} href="https://chatgpt.com/">ChatGPT</a>&nbsp;&nbsp;'
            f'<a {_a} href="https://tongyi.aliyun.com/wanxiang">通义万相</a><br>'
            f'<a {_a} href="https://aiwatermarkremover.dev/zh">去水印（即梦/豆包专用）</a>&nbsp;&nbsp;'
            f'<a {_a} href="https://shuiyinyun.com/">水印云</a>')
        ai_links.setObjectName('AiLinks')
        ai_links.setOpenExternalLinks(True)
        ai_links.setToolTip('点击在浏览器打开；AI 生成的图常带角标水印，可先用去水印工具处理')
        ai_l.addWidget(ai_links)
        ai_note = QLabel('生成后：回到本软件 → 选择图片 → 线稿模式 → 生成 STL')
        ai_note.setObjectName('AiTip')
        ai_note.setWordWrap(True)
        ai_l.addWidget(ai_note)
        layout.addWidget(ai_card)

        mode_group = QGroupBox('输入模式')
        mode_layout = QHBoxLayout(mode_group)
        mode_layout.setContentsMargins(10, 6, 10, 6)
        self._radio_lineart = QRadioButton('线稿')
        self._radio_photo = QRadioButton('照片')
        self._radio_lineart.setChecked(True)
        self._radio_lineart.toggled.connect(self._on_mode_changed)
        self._radio_photo.toggled.connect(self._on_mode_changed)
        mode_layout.addWidget(self._radio_lineart)
        mode_layout.addWidget(self._radio_photo)
        layout.addWidget(mode_group)
        preview_group = QGroupBox('预览')
        preview_layout = QVBoxLayout(preview_group)
        preview_layout.setContentsMargins(10, 6, 10, 6)
        preview_layout.setSpacing(4)
        self._lbl_original = QLabel('未加载图片')
        self._lbl_original.setObjectName('PreviewLabel')
        self._lbl_original.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_original.setFixedHeight(130)
        preview_layout.addWidget(self._lbl_original)
        btn_preview = QPushButton('🔍  预览线稿')
        btn_preview.setObjectName('btnSecondary')
        btn_preview.setMinimumHeight(30)
        btn_preview.clicked.connect(self._on_preview)
        preview_layout.addWidget(btn_preview)
        self._lbl_lineart = QLabel('未预览')
        self._lbl_lineart.setObjectName('PreviewLabel')
        self._lbl_lineart.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_lineart.setFixedHeight(130)
        preview_layout.addWidget(self._lbl_lineart)
        layout.addWidget(preview_group)
        params_group = QGroupBox('参数设置')
        params_form = QFormLayout(params_group)
        params_form.setContentsMargins(10, 6, 10, 6)
        params_form.setSpacing(6)
        params_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        params_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self._chk_invert = QCheckBox('反色')
        self._chk_invert.setChecked(True)
        self._chk_invert.toggled.connect(self._debounce_params)
        params_form.addRow(self._chk_invert)
        self._chk_adaptive = QCheckBox('自适应阈值')
        self._chk_adaptive.setChecked(True)
        self._chk_adaptive.toggled.connect(self._on_adaptive_changed)
        params_form.addRow(self._chk_adaptive)
        self._spin_threshold = StepSpinBox()
        self._spin_threshold.setRange(1, 255)
        self._spin_threshold.setValue(128)
        self._spin_threshold.set_default(128)
        self._spin_threshold.setEnabled(False)
        self._spin_threshold.valueChanged.connect(self._debounce_params)
        params_form.addRow('阈值:', self._spin_threshold)
        self._spin_width = StepDoubleSpinBox()
        self._spin_width.setRange(0.2, 20.0)
        self._spin_width.setSingleStep(0.1)
        self._spin_width.setValue(1.5)
        self._spin_width.set_default(1.5)
        self._spin_width.setSuffix(' mm')
        self._spin_width.valueChanged.connect(self._debounce_params)
        params_form.addRow('线宽:', self._spin_width)
        self._spin_thickness = StepDoubleSpinBox()
        self._spin_thickness.setRange(0.2, 20.0)
        self._spin_thickness.setSingleStep(0.1)
        self._spin_thickness.setValue(2.0)
        self._spin_thickness.set_default(2.0)
        self._spin_thickness.setSuffix(' mm')
        self._spin_thickness.valueChanged.connect(self._debounce_params)
        params_form.addRow('厚度:', self._spin_thickness)
        self._spin_scale = StepDoubleSpinBox()
        self._spin_scale.setRange(5, 200)
        self._spin_scale.setSingleStep(5)
        self._spin_scale.setValue(30)
        self._spin_scale.set_default(30)
        self._spin_scale.setSuffix(' %')
        self._spin_scale.setToolTip('输出模型相对原图尺寸的百分比')
        self._spin_scale.valueChanged.connect(self._debounce_params)
        params_form.addRow('缩放:', self._spin_scale)
        self._slider_smooth = QSlider(Qt.Orientation.Horizontal)
        self._slider_smooth.setRange(0, 5)
        self._slider_smooth.setValue(0)
        self._slider_smooth.valueChanged.connect(self._debounce_params)
        self._lbl_smooth = QLabel('0')
        self._lbl_smooth.setFixedWidth(16)
        smooth_row = QHBoxLayout()
        smooth_row.addWidget(self._slider_smooth)
        smooth_row.addWidget(self._lbl_smooth)
        params_form.addRow('平滑:', smooth_row)
        self._spin_dpi = StepSpinBox()
        self._spin_dpi.setRange(72, 600)
        self._spin_dpi.setValue(96)
        self._spin_dpi.set_default(96)
        self._spin_dpi.valueChanged.connect(self._debounce_params)
        params_form.addRow('DPI:', self._spin_dpi)
        layout.addWidget(params_group)
        self._photo_group = QGroupBox('照片参数')
        photo_form = QFormLayout(self._photo_group)
        photo_form.setContentsMargins(10, 6, 10, 6)
        photo_form.setSpacing(6)
        photo_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        photo_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self._spin_canny_low = StepSpinBox()
        self._spin_canny_low.setRange(0, 255)
        self._spin_canny_low.setValue(50)
        self._spin_canny_low.set_default(50)
        self._spin_canny_low.valueChanged.connect(self._debounce_params)
        photo_form.addRow('Canny低:', self._spin_canny_low)
        self._spin_canny_high = StepSpinBox()
        self._spin_canny_high.setRange(0, 255)
        self._spin_canny_high.setValue(150)
        self._spin_canny_high.set_default(150)
        self._spin_canny_high.valueChanged.connect(self._debounce_params)
        photo_form.addRow('Canny高:', self._spin_canny_high)
        self._spin_close = StepSpinBox()
        self._spin_close.setRange(1, 10)
        self._spin_close.setValue(3)
        self._spin_close.set_default(3)
        self._spin_close.valueChanged.connect(self._debounce_params)
        photo_form.addRow('闭合核:', self._spin_close)
        self._spin_dilate = StepSpinBox()
        self._spin_dilate.setRange(1, 10)
        self._spin_dilate.setValue(1)
        self._spin_dilate.set_default(1)
        self._spin_dilate.valueChanged.connect(self._debounce_params)
        photo_form.addRow('膨胀核:', self._spin_dilate)
        self._photo_group.setVisible(False)
        layout.addWidget(self._photo_group)

        # ---- 底板与包边 ----
        feat_group = QGroupBox('底板与包边')
        feat_form = QFormLayout(feat_group)
        feat_form.setContentsMargins(10, 6, 10, 6)
        feat_form.setSpacing(6)
        feat_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        feat_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self._chk_plate = QCheckBox('启用底板')
        self._chk_plate.setToolTip('沿模型最外圈轮廓向下拉伸的实心底板，与图案合并输出')
        self._chk_plate.toggled.connect(self._update_plate_ui)
        feat_form.addRow(self._chk_plate)

        self._combo_plate_shape = QComboBox()
        self._combo_plate_shape.addItem('跟随轮廓', 'contour')
        self._combo_plate_shape.addItem('圆形', 'circle')
        self._combo_plate_shape.addItem('方形', 'square')
        self._combo_plate_shape.addItem('长方形', 'rectangle')
        self._combo_plate_shape.currentIndexChanged.connect(lambda _i: self._update_plate_ui())
        feat_form.addRow('形状:', self._combo_plate_shape)

        self._spin_plate_height = StepDoubleSpinBox()
        self._spin_plate_height.setRange(0.2, 50.0)
        self._spin_plate_height.setSingleStep(0.5)
        self._spin_plate_height.setValue(2.0)
        self._spin_plate_height.set_default(2.0)
        self._spin_plate_height.setSuffix(' mm')
        self._spin_plate_height.setToolTip('底板从图案底部向下拉伸的高度')
        feat_form.addRow('底板高:', self._spin_plate_height)

        self._spin_plate_margin = StepDoubleSpinBox()
        self._spin_plate_margin.setRange(0.0, 100.0)
        self._spin_plate_margin.setSingleStep(0.5)
        self._spin_plate_margin.setValue(2.0)
        self._spin_plate_margin.set_default(2.0)
        self._spin_plate_margin.setSuffix(' mm')
        self._spin_plate_margin.setToolTip('外沿值：底板轮廓向外延伸的距离')
        feat_form.addRow('外沿:', self._spin_plate_margin)

        self._chk_plate_auto = QCheckBox('自动大小（按模型轮廓）')
        self._chk_plate_auto.setChecked(True)
        self._chk_plate_auto.toggled.connect(lambda _c: self._update_plate_ui())
        feat_form.addRow(self._chk_plate_auto)

        self._lbl_size1 = QLabel('宽:')
        self._spin_size1 = StepDoubleSpinBox()
        self._spin_size1.setRange(5.0, 1000.0)
        self._spin_size1.setSingleStep(5.0)
        self._spin_size1.setValue(60.0)
        self._spin_size1.set_default(60.0)
        self._spin_size1.setSuffix(' mm')
        feat_form.addRow(self._lbl_size1, self._spin_size1)

        self._lbl_size2 = QLabel('长:')
        self._spin_size2 = StepDoubleSpinBox()
        self._spin_size2.setRange(5.0, 1000.0)
        self._spin_size2.setSingleStep(5.0)
        self._spin_size2.setValue(80.0)
        self._spin_size2.set_default(80.0)
        self._spin_size2.setSuffix(' mm')
        feat_form.addRow(self._lbl_size2, self._spin_size2)

        self._chk_border = QCheckBox('启用包边')
        self._chk_border.setToolTip('沿图案最外圈外侧再生成一圈与图案线条相同的凸起线条')
        feat_form.addRow(self._chk_border)

        self._spin_border_gap = StepDoubleSpinBox()
        self._spin_border_gap.setRange(0.0, 50.0)
        self._spin_border_gap.setSingleStep(0.5)
        self._spin_border_gap.setValue(1.0)
        self._spin_border_gap.set_default(1.0)
        self._spin_border_gap.setSuffix(' mm')
        self._spin_border_gap.setToolTip('包边与图案最外圈的间距；包边线宽与「线宽」参数相同')
        feat_form.addRow('包边间距:', self._spin_border_gap)

        layout.addWidget(feat_group)
        self._update_plate_ui()
        ops_group = QGroupBox('模型操作')
        ops_layout = QVBoxLayout(ops_group)
        ops_layout.setContentsMargins(10, 6, 10, 6)
        ops_layout.setSpacing(6)
        btn_repair = QPushButton('🔧  一键修复')
        btn_repair.setObjectName('btnSecondary')
        btn_repair.setMinimumHeight(30)
        btn_repair.clicked.connect(lambda: self.repair_requested.emit())
        ops_layout.addWidget(btn_repair)
        simplify_row = QHBoxLayout()
        simplify_row.addWidget(QLabel('保留:'))
        self._spin_simplify = StepDoubleSpinBox()
        self._spin_simplify.setRange(1, 100)
        self._spin_simplify.setDecimals(0)
        self._spin_simplify.setValue(50)
        self._spin_simplify.set_default(50)
        self._spin_simplify.setSuffix(' %')
        simplify_row.addWidget(self._spin_simplify)
        ops_layout.addLayout(simplify_row)
        btn_simplify = QPushButton('✂  简化模型')
        btn_simplify.setObjectName('btnSecondary')
        btn_simplify.setMinimumHeight(30)
        btn_simplify.clicked.connect(
            lambda: self.simplify_requested.emit(
                {'action': 'simplify', 'percent': self._spin_simplify.value()}
            )
        )
        ops_layout.addWidget(btn_simplify)
        layout.addWidget(ops_group)

        # ---- 底部操作区：位于滚动内容的最末尾，随滚动条滚到底 ----
        layout.addSpacing(6)
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet('background-color: #dde3f0; max-height: 1px; border: none;')
        layout.addWidget(sep)
        layout.addSpacing(6)

        btn_generate = QPushButton('🚀  生成 STL')
        btn_generate.setObjectName('btnGenerate')
        btn_generate.setMinimumHeight(46)
        btn_generate.clicked.connect(self._on_generate)
        layout.addWidget(btn_generate)
        btn_export = QPushButton('💾  下载 STL')
        btn_export.setObjectName('btnExport')
        btn_export.setMinimumHeight(40)
        btn_export.clicked.connect(lambda: self.export_requested.emit())
        layout.addWidget(btn_export)
        btn_bambu = QPushButton('🖨  导入拓竹切片')
        btn_bambu.setObjectName('btnBambu')
        btn_bambu.setMinimumHeight(40)
        btn_bambu.clicked.connect(lambda: self.bambu_requested.emit())
        layout.addWidget(btn_bambu)
        btn_find_me = QPushButton('📍  找到我')
        btn_find_me.setObjectName('btnFindMe')
        btn_find_me.setMinimumHeight(40)
        btn_find_me.setToolTip('关注 9号造物：社媒直链与微信收款码')
        btn_find_me.clicked.connect(lambda: self.findme_requested.emit())
        layout.addWidget(btn_find_me)

        layout.addStretch()
        scroll.setWidget(container)
        outer.addWidget(scroll)

    # 2026-10-01 新增：底板与包边
    def _update_plate_ui(self):
        on = self._chk_plate.isChecked()
        shape = self._combo_plate_shape.currentData() or 'contour'
        self._combo_plate_shape.setEnabled(on)
        self._spin_plate_height.setEnabled(on)
        self._spin_plate_margin.setEnabled(on)
        auto_ok = on and shape != 'contour'
        self._chk_plate_auto.setEnabled(auto_ok)
        auto = self._chk_plate_auto.isChecked() if auto_ok else True
        has_size1 = on and shape in ('circle', 'square', 'rectangle')
        self._lbl_size1.setVisible(has_size1)
        self._spin_size1.setVisible(has_size1)
        has_size2 = on and shape == 'rectangle'
        self._lbl_size2.setVisible(has_size2)
        self._spin_size2.setVisible(has_size2)
        manual = has_size1 and not auto
        self._spin_size1.setEnabled(manual)
        self._spin_size2.setEnabled(manual and shape == 'rectangle')
        if shape == 'circle':
            self._lbl_size1.setText('直径:')
        elif shape == 'square':
            self._lbl_size1.setText('边长:')
        else:
            self._lbl_size1.setText('宽:')

    def get_feature_params(self):
        shape = self._combo_plate_shape.currentData() or 'contour'
        plate = PlateParams(
            enabled=self._chk_plate.isChecked(),
            height=self._spin_plate_height.value(),
            margin=self._spin_plate_margin.value(),
            shape=shape,
            auto_size=self._chk_plate_auto.isChecked(),
            diameter=self._spin_size1.value(),
            width=self._spin_size1.value(),
            length=self._spin_size2.value(),
        )
        border = BorderParams(
            enabled=self._chk_border.isChecked(),
            gap=self._spin_border_gap.value(),
        )
        return FeatureParams(line_width=self._spin_width.value(), plate=plate, border=border)

    # 原 gui/image_panel.py:406
    def _on_open_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, '打开图片', '', '图片文件 (*.png *.jpg *.jpeg *.bmp *.tiff *.tif *.webp)'
        )
        if path:
            self._image_path = path
            self.image_loaded.emit(path)
            self._update_preview()
            self._debounce_params()

    # 2026-09-25 新增：复制 AI 线稿提示词到剪贴板
    def _on_copy_prompt(self):
        QApplication.clipboard().setText(AI_LINEART_PROMPT)
        self._btn_copy_prompt.setText('✓  已复制，去上方 AI 网站粘贴使用')
        QTimer.singleShot(2500, lambda: self._btn_copy_prompt.setText('📋  一键复制线稿提示词'))

    # 原 gui/image_panel.py:417
    def _update_preview(self):
        if not self._image_path:
            return
        try:
            with open(self._image_path, 'rb') as f:
                data = np.frombuffer(f.read(), dtype=np.uint8)
            img = cv2.imdecode(data, cv2.IMREAD_COLOR)
            if img is None:
                return
            h, w = img.shape[:2]
            lbl_h = self._lbl_original.height()
            lbl_w = self._lbl_original.width()
            if lbl_w < 10:
                lbl_w = 240
            if lbl_h < 10:
                lbl_h = 110
            scale = min(lbl_w / w, lbl_h / h)
            new_w = int(w * scale)
            new_h = int(h * scale)
            display = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)
            qimg = numpy_to_qimage(display)
            pixmap = QPixmap.fromImage(qimg)
            self._lbl_original.setPixmap(pixmap)
        except Exception:
            return

    # 原 gui/image_panel.py:443
    def _on_mode_changed(self):
        is_photo = self._radio_photo.isChecked()
        self._photo_group.setVisible(is_photo)
        self._params.mode = 'photo' if is_photo else 'lineart'
        self._debounce_params()

    # 原 gui/image_panel.py:449
    def _on_adaptive_changed(self, checked):
        self._spin_threshold.setEnabled(not checked)
        self._debounce_params()

    # 原 gui/image_panel.py:453
    def _on_preview(self):
        if not self._image_path:
            return
        self._sync_params()
        try:
            from image_processor import preview_lineart
            _, binary = preview_lineart(self._image_path, self._params)
            qimg = numpy_to_qimage(binary)
            pixmap = QPixmap.fromImage(qimg)
            lbl_w = self._lbl_lineart.width()
            lbl_h = self._lbl_lineart.height()
            if lbl_w < 10:
                lbl_w = 240
            if lbl_h < 10:
                lbl_h = 110
            scaled = pixmap.scaled(
                lbl_w, lbl_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._lbl_lineart.setPixmap(scaled)
        except Exception as e:
            QMessageBox.warning(self, '预览失败', f'无法处理图片:\n{str(e)}')

    # 原 gui/image_panel.py:474
    def _on_generate(self):
        if not self._image_path:
            return
        self._sync_params()
        self.generate_requested.emit()

    # 原 gui/image_panel.py:480
    def _sync_params(self):
        self._params.mode = 'photo' if self._radio_photo.isChecked() else 'lineart'
        self._params.invert = self._chk_invert.isChecked()
        self._params.threshold = 0 if self._chk_adaptive.isChecked() else self._spin_threshold.value()
        self._params.line_width = self._spin_width.value()
        self._params.smoothing = self._slider_smooth.value()
        self._params.scale_percent = self._spin_scale.value()
        self._params.canny_low = self._spin_canny_low.value()
        self._params.canny_high = self._spin_canny_high.value()
        self._params.close_kernel = self._spin_close.value()
        self._params.dilate_kernel = self._spin_dilate.value()
        self._lbl_smooth.setText(str(self._params.smoothing))

    # 原 gui/image_panel.py:493
    def _debounce_params(self):
        self._debounce.start()

    # 原 gui/image_panel.py:496
    def _emit_params(self):
        self._sync_params()
        self.params_changed.emit(self._params)

    # 原 gui/image_panel.py:500
    @property
    def image_path(self):
        return self._image_path

    # 原 gui/image_panel.py:504
    @property
    def params(self):
        self._sync_params()
        return self._params

    # 原 gui/image_panel.py:509
    def get_dpi(self):
        return self._spin_dpi.value()

    # 原 gui/image_panel.py:512
    def get_thickness(self):
        return self._spin_thickness.value()
