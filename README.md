# 9号造物stl转换工具

> 🌐 **9号造物（Maker9）**：[产品介绍与最新版下载](https://maker9.cn/products/stl-converter/) · [博客首页](https://maker9.cn/) · [留言联系](https://maker9.cn/contact)

一个把**图片转换成 3D 打印 STL** 的桌面工具，专为**掐丝珐琅（景泰蓝）工艺**与平面浮雕类手工场景打磨：导入一张线稿或照片，实时预览提取效果，一键生成带底板、带包边的可打印模型，并可直接送入 Bambu Studio 切片。

软件由 **9号造物** 免费提供给爱好者与手艺人使用。

---

## 主要功能

### 图像 → 轮廓
- **两种输入模式**
  - `线稿`：适合白底黑线的矢量风格图，走二值化 / 自适应阈值提取
  - `照片`：适合灰度连续的真实图片，走 Canny 边缘检测
- 可调参数：阈值、反色、Canny 上下限、闭运算核、膨胀核、线宽、平滑度、缩放比例
- 处理结果实时预览，改参数即时可见

### 轮廓 → 三维模型
- 轮廓多边形化并拉伸成实体网格（Shapely + trimesh + manifold3d 布尔引擎）
- **底板**：沿最外圈轮廓向下拉伸的实心底板，可选「跟随轮廓」或自动/自定义圆形、矩形尺寸
- **包边**：外沿留白间隙可调
- 像素 → 毫米换算基于可配置 DPI，控制成品实际尺寸

### 模型处理
- **一键修复**：基于 pymeshlab 的网格自检与修补（非流形、破洞、法线等）
- **按比例简化（抽面）**：指定目标面数百分比，在保留边界的前提下减面，显著降低切片负担
- OpenGL 实时三维视口预览（PyOpenGL + QOpenGLWidget）

### 导出与联动
- 导出标准 `.stl`
- 一键在 **Bambu Studio** 中打开导出的模型（自动搜索常见安装路径与注册表）

---

## 环境要求

- **系统**：Windows 10 / 11（x64）
- **Python**：3.12（发布版 exe 无需安装 Python）
- **显卡**：支持 OpenGL 2.1 及以上（无独立显卡时自动回退到软件渲染）

## 依赖

详见 [requirements.txt](requirements.txt)：

| 依赖 | 版本 | 用途 |
| --- | --- | --- |
| PyQt6 | 6.11.0 | 图形界面 |
| PyOpenGL | 3.1.10 | 三维视口渲染 |
| opencv-python | 4.13.0.92 | 图像处理与边缘提取 |
| numpy | 2.2.6 | 数值计算 |
| scipy | 1.14.1 | 科学计算支撑 |
| trimesh | 4.5.3 | 网格构建与导出 |
| pymeshlab | 2025.7.post1 | 网格修复与抽面 |
| shapely | 2.0.6 | 轮廓多边形运算 |
| manifold3d | 3.5.1 | 布尔运算引擎 |
| Pillow | 12.2.0 | 图像读写 |

---

## 运行方式

### 方式一：直接运行发布版 exe（推荐）

1. 到 [Releases](https://github.com/starxxy/9haozaowu-stl-converter/releases) 下载最新的 `9haozaowu-stl-converter_vX.Y_Windows.zip`
2. 解压到任意**英文路径**目录
3. 双击 `9号造物stl转换工具.exe`

> exe 为单文件打包，首次启动需解包到临时目录，等待数秒属正常现象。
> 若杀毒软件拦截，请添加信任（PyInstaller 打包的程序常被误报）。

### 方式二：从源码运行

```bash
# 建议使用 Python 3.12
pip install -r requirements.txt

python main.py
```

### 方式三：自行打包

```bash
pip install pyinstaller

pyinstaller 9号造物stl转换工具.spec --noconfirm
```

产物位于 `dist/9号造物stl转换工具.exe`。

spec 文件使用 `SPECPATH` 定位源码与资源，不含任何开发机绝对路径，可直接在其他机器复现构建；并内置了打包瘦身规则，剔除测试数据与用不到的可选组件。

---

## 项目结构

```
.
├── main.py                 # 程序入口、启动页、全局异常处理
├── image_processor.py      # 图像预处理与轮廓提取
├── mesh_generator.py       # 轮廓 → STL 网格生成
├── mesh_ops.py             # 网格修复与抽面简化
├── utils.py                # 参数数据类与单位换算
├── bambu_launcher.py       # Bambu Studio 查找与唤起
├── gui/
│   ├── main_window.py      # 主窗口与流程编排
│   ├── image_panel.py      # 左侧参数面板
│   ├── viewport.py         # OpenGL 三维视口
│   ├── stepper.py          # 步进输入控件
│   ├── findme_dialog.py    # 「找到我」弹窗
│   └── styles.qss          # 界面样式
├── resources/              # 图标与二维码
└── 9号造物stl转换工具.spec   # PyInstaller 打包配置
```

## 使用流程

```
导入图片 → 选择模式与参数 → 实时预览
        → 设置厚度 / DPI / 底板 / 包边
        → 生成模型 → （可选）一键修复 → （可选）按比例抽面
        → 导出 STL → 在 Bambu Studio 中打开切片
```

---

## 发布说明

- **源码包**：本仓库全部内容，直接 Git 克隆或下载 Zip
- **可执行文件包**： Releases 中的 `9号造物stl转换工具.zip`（单 exe，体积较大，超过代码仓库单文件限制，故不入库）

## 找到我

- MakerWorld 国际站（下载模型并助力）：<https://makerworld.com/@stary19>
- MakerWorld 中国（投一张助力券）：<https://makerworld.com.cn/zh/@9hao>
- 哔哩哔哩：<https://space.bilibili.com/50622066>

软件完全免费。如果它帮到了你，欢迎在弹窗里扫码请我一杯咖啡 ☕

## 许可

本工具由 9号造物 免费提供，可用于个人与手工艺创作；再分发请保留来源说明。
