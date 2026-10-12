# -*- mode: python ; coding: utf-8 -*-
# 9号造物 STL 转换工具 — PyInstaller 打包配置
#
# 用法（在本目录下执行）：
#     pyinstaller --noconfirm 9号造物stl转换工具.spec
#
# 产物：单文件 exe，双击即用，无需安装 Python 环境。
#
# 本配置做了两类瘦身，功能完全不受影响：
#   A. 排除与本作无关的第三方大包（torch / paddle / transformers 等），
#      避免构建机上的机器学习环境被顺带打进 exe（见下方 _DEAD_PACKAGES）。
#   B. 剔除运行期永远不会被加载的死重（旧版 FFmpeg、AVIF 插件、Qt PDF、
#      pymeshlab 测试网格与静态库，约 26 MB）。

import os

# SPECPATH 由 PyInstaller 注入，指向本 .spec 文件所在目录，
# 因此本配置可随源码一起分发，不依赖任何开发机上的绝对路径。
project = SPECPATH

# ---------------------------------------------------------------------------
# 与本作无关的第三方大包（深度学习 / 大模型 / 数据科学 / 音视频 / 加密 等）。
# 构建机若装有这些包，PyInstaller 会顺着 trimesh、scipy 等库的“可选导入”
# 把它们整包拖进依赖图（实测 torch 一项就能让 exe 膨胀 2.4 GB）。
# 本软件只用到：PyQt6、PyOpenGL、OpenCV、NumPy、SciPy、trimesh、pymeshlab、
# Shapely、manifold3d、Pillow —— 其余全部显式排除，功能不受任何影响：
# 上述库对 numba / pandas / torch 之类本来就是“有则加速、无则回退 numpy”。
# ---------------------------------------------------------------------------
_DEAD_PACKAGES = [
    # 深度学习与模型
    'torch', 'torchvision', 'torchaudio', 'torchgen', 'functorch',
    'paddle', 'paddleocr', 'paddlenlp',
    'transformers', 'tokenizers', 'huggingface_hub', 'hf_xet',
    'onnxruntime', 'tensorboard', 'grpc',
    # 数据科学（均为可选加速 / 可选依赖）
    'numba', 'llvmlite', 'pyarrow', 'pandas',
    'sklearn', 'skimage', 'matplotlib', 'mpl_toolkits', 'sympy',
    # 音视频（本软件只处理静态图片）
    'soundfile', 'librosa', 'mutagen', 'imageio', 'av',
    # 加密与密钥环（未使用）
    'cryptography', 'Crypto', 'Cryptodome', 'secretstorage', 'keyring',
    # pywin32 扩展（查找 Bambu Studio 只用标准库 winreg）
    'pythonwin', 'win32com', 'win32api', 'win32gui', 'win32con',
    'pywintypes', 'pythoncom', 'isapi',
    # 其他无关大件
    'lxml', 'pygame', 'IPython', 'jinja2', 'pydantic', 'pydantic_core',
]

a = Analysis(
    [os.path.join(project, 'main.py')],
    pathex=[project],
    binaries=[],
    datas=[
        (os.path.join(project, 'resources', '*'), 'resources'),
        (os.path.join(project, 'gui', 'styles.qss'), 'gui'),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=_DEAD_PACKAGES,
    noarchive=False,
)

# ---------------------------------------------------------------------------
# 剔除无用文件（全部为运行期永远不会被加载的死重，逐项说明理由）
#   1. cv2/opencv_videoio_ffmpeg4100_64.dll —— 本机构建环境里 cv2 为 4.13，
#      只有 4130 那份会被 cv2.pyd 加载，4100 是历史安装残留。
#   2. pymeshlab/tests/** —— MeshLab 官方单元测试用的示例网格（bunny.obj 等）。
#   3. pymeshlab/*.lib —— 链接期用的静态库，运行时由同名 .dll 提供实现。
#   4. PIL/_avif.*.pyd —— AVIF 解码器；本软件图片读取走 cv2.imread，
#      本来就不支持 AVIF，Pillow 也按需加载插件，缺失不影响其他格式。
#   5. Qt6Pdf.dll / qpdf.dll —— Qt 的 PDF 输出与 PDF 图片插件，界面未使用。
# ---------------------------------------------------------------------------
# 兜底：某些第三方库的 hook 可能把上面已排除的包的二进制文件（.dll/.pyd）
# 又塞回 binaries/datas，这里按顶层包名再过滤一次。
# 注意：只作用于 binaries / datas，不动 a.pure（纯 Python 由 excludes 处理）。
_DEAD_PREFIXES = tuple(p.lower() for p in _DEAD_PACKAGES)

_PRUNE_EXACT = {
    'cv2/opencv_videoio_ffmpeg4100_64.dll',
    'pil/_avif.cp312-win_amd64.pyd',
    'pyqt6/qt6/bin/qt6pdf.dll',
    'pyqt6/qt6/plugins/imageformats/qpdf.dll',
}


def _prune(entry):
    name = str(entry[0]).replace('\\', '/').lower()
    top = name.split('/')[0]
    for dead in _DEAD_PREFIXES:
        if top == dead or top.startswith(dead + '.'):
            return True
    if name in _PRUNE_EXACT:
        return True
    if name.startswith('pymeshlab/tests/'):
        return True
    if name.startswith('pymeshlab/') and name.endswith('.lib'):
        return True
    return False


a.binaries = [b for b in a.binaries if not _prune(b)]
a.datas = [d for d in a.datas if not _prune(d)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='9号造物stl转换工具',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # 不启用 UPX：压缩后体积虽更小，但极易被杀毒软件误报为木马，
    # 影响分发给普通用户，故宁可不压。
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(project, 'resources', 'icon.ico'),
)
