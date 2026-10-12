# -*- coding: utf-8 -*-
"""「找到我」弹窗：社媒直链 + 微信收款码 + 免费声明。

视觉规范同 gui/styles.qss（浅灰底 / 主色 #4f6df5）。
"""

import os
import sys

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout


def _resource_path(relative_path):
    """打包后优先从 _MEIPASS 读取资源，否则回退到项目根目录（本文件位于 gui/ 下）。"""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', relative_path)


class FindMeDialog(QDialog):
    """「找到我」弹窗：3 条社媒直链 + 微信收款码 + 免费声明。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('9号造物 · STL 掐丝转换工具')
        self.setObjectName('FindMeDialog')
        self.setFixedWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(12)

        title = QLabel('9号造物 · STL 掐丝转换工具')
        title.setObjectName('FindMeTitle')
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        subtitle = QLabel('本软件由 9号造物 免费提供')
        subtitle.setObjectName('FindMeSubtitle')
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)

        # 微信收款码（resources/二维码.png，打包时随 resources 目录一并收录）
        qr_label = QLabel()
        qr_label.setObjectName('FindMeQR')
        qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_path = _resource_path(os.path.join('resources', '二维码.png'))
        pm = QPixmap(qr_path) if os.path.exists(qr_path) else QPixmap()
        if pm.isNull():
            qr_label.setText('收款码图片缺失')
        else:
            qr_label.setPixmap(pm.scaled(
                220, 220,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        layout.addWidget(qr_label)

        qr_caption = QLabel('微信收款码 · 您的支持是 9号造物 的动力')
        qr_caption.setObjectName('FindMeCaption')
        qr_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(qr_caption)

        # 社媒直链（点击在浏览器打开）
        _a = 'style="color: #4f6df5; text-decoration: none;"'
        links = QLabel(
            f'<a {_a} href="https://makerworld.com/@stary19">🚀 MakerWorld（国际站）· 下载模型并为我助力 @stary19</a><br>'
            f'<a {_a} href="https://makerworld.com.cn/zh/@9hao">🏆 MakerWorld 中国 · 投一张助力券支持 @9hao</a><br>'
            f'<a {_a} href="https://space.bilibili.com/50622066?spm_id_from=333.1007.0.0">📺 哔哩哔哩 · 关注我的 B 站频道</a>')
        links.setObjectName('FindMeLinks')
        links.setOpenExternalLinks(True)
        links.setWordWrap(True)
        layout.addWidget(links)

        btn_enter = QPushButton('进入软件')
        btn_enter.setObjectName('btnFindMeEnter')
        btn_enter.setMinimumHeight(38)
        btn_enter.clicked.connect(self.accept)
        layout.addWidget(btn_enter)
