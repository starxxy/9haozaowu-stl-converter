# -*- coding: utf-8 -*-
"""增强数字输入组件。

让参数输入更顺手：
- 双击 → 一键重置为默认值
- 按住 Ctrl 点方向键/滚轮/按钮 → 细步进（步长 ÷10）
- 按住 Shift → 大步进（步长 ×10）
- 右键菜单 → 快捷加减 / 重置默认
- 超范围输入自动夹紧（Qt 内置），tooltip 常驻显示范围与默认值
"""
from PyQt6.QtWidgets import QSpinBox, QDoubleSpinBox, QMenu, QApplication
from PyQt6.QtCore import Qt, QTimer


class _StepperMixin:
    """QSpinBox / QDoubleSpinBox 共用增强逻辑。"""

    _init_done = False

    def _stepper_init(self):
        self._default = None
        self._value_before_focus = None
        self._init_done = True

    # ---- 默认值 ----
    def set_default(self, value):
        self._default = value
        self._update_tip()

    def reset_to_default(self):
        if self._default is not None:
            self.setValue(self._default)

    def _update_tip(self):
        rng = f'{self.minimum()} – {self.maximum()}{self.suffix()}'
        tip = f'范围 {rng}\n直接输入数值，回车跳到下一项，Esc 撤销'
        if self._default is not None:
            tip += f'\n右键可重置默认（{self._default}{self.suffix()}）'
        self.setToolTip(tip)

    # ---- 步进（方向键 / 滚轮 / 上下按钮都经过这里） ----
    def stepBy(self, steps):
        if not self._init_done:
            self._stepper_init()
        mods = QApplication.keyboardModifiers()
        base = self.singleStep()
        if mods & Qt.KeyboardModifier.ControlModifier:
            self.setSingleStep(self._fine_step(base))
        elif mods & Qt.KeyboardModifier.ShiftModifier:
            self.setSingleStep(base * 10)
        try:
            super().stepBy(steps)
        finally:
            self.setSingleStep(base)

    def _fine_step(self, base):
        raise NotImplementedError

    # ---- 键盘输入体验：全选、回车跳下一项、Esc 撤销 ----
    def focusInEvent(self, event):
        self._value_before_focus = self.value()
        super().focusInEvent(event)
        # 等焦点事件走完再全选，保证直接打字就覆盖旧值
        QTimer.singleShot(0, self.selectAll)

    def mousePressEvent(self, event):
        if not self.hasFocus():
            self.setFocus()
            self.selectAll()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.interpretText()
            self.focusNextChild()
            return
        if key == Qt.Key.Key_Escape:
            if self._value_before_focus is not None:
                self.setValue(self._value_before_focus)
                self.selectAll()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        if not self._init_done:
            self._stepper_init()
        menu = QMenu(self)
        menu.addAction(f'增加（当前 {self.text()}）', lambda: self.stepBy(1))
        menu.addAction(f'减少（当前 {self.text()}）', lambda: self.stepBy(-1))
        menu.addSeparator()
        if self._default is not None:
            act = menu.addAction(f'重置为默认 {self._default}{self.suffix()}',
                                 self.reset_to_default)
            act.setEnabled(self.value() != self._default)
        menu.exec(event.globalPos())


class StepSpinBox(_StepperMixin, QSpinBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._stepper_init()

    def _fine_step(self, base):
        return max(1, base // 10)


class StepDoubleSpinBox(_StepperMixin, QDoubleSpinBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._stepper_init()
        self.setDecimals(2)

    def _fine_step(self, base):
        return max(0.01, base / 10)
