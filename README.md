# AI 表情包九宫格工厂 v1.0

> 极简极客风桌面工具 —— 将九宫格大图智能切分为 9 张表情包小图，一键输出微信/QQ 直发格式。

![Python](https://img.shields.io/badge/Python-3.11-blue)
![PySide6](https://img.shields.io/badge/GUI-PySide6-green)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## 功能亮点

- **智能切图**：自动识别 ChatGPT 生成的九宫格白边/黑线边界，精准扣图
- **盲切回退**：完美 1:1 图片自动等分，无需手动调参
- **拖拽操作**：直接拖入图片或文件夹，批量静默处理
- **微信优化**：一键输出 240×240 PNG（含透明通道），体积自动压至 1MB 内
- **极客暗色界面**：高对比度、零干扰、专注效率

---

## 获取 EXE（Windows 用户）

### 方法一：从 GitHub Actions 下载（推荐）

1. 进入本仓库的 **[Actions](../../actions)** 页面
2. 点击最新一次成功的 `Build Windows EXE` 运行记录
3. 在页面底部 **Artifacts** 区域下载 `AI表情包工厂-Windows-x64.zip`
4. 解压后双击 `AI表情包工厂.exe` 即可运行

### 方法二：本地手动打包

```bash
# 需要 Windows + Python 3.11
pip install numpy opencv-python-headless Pillow PySide6 pyinstaller
pyinstaller emoji_factory.spec
# 产出在 dist/AI表情包工厂/ 目录下
```

---

## 使用方法

1. **打开应用** → 双击 `AI表情包工厂.exe`
2. **拖入图片** → 把九宫格大图直接拖到窗口上（也可点击"选择图片"按钮）
3. **查看预览** → 界面自动展示切分后的 3×3 预览网格
4. **自动保存** → 切好的 9 张小图自动存放在原图同级的 `原文件名_切图_时间戳/` 文件夹中

### 设置选项

| 选项 | 说明 |
|------|------|
| 微信优化 | 开启后输出 240×240 正方形 PNG，关闭则保持原始高清尺寸 |
| 尺寸调节 | 自定义输出边长（64-1024px）|
| 智能修整 | 自动去除每个小格的多余白边，使主体居中 |

### 批量处理

- 直接拖入包含多张大图的**文件夹**
- 或一次选中多张图片
- 应用会自动排队静默处理，逐张输出

---

## 命令行模式（高级）

不想打开 GUI？直接用命令行批量处理：

```bash
python cli.py 大图.png
python cli.py ./素材文件夹 --size 240
python cli.py a.png b.png --no-wechat  # 保持高清原比例
```

---

## 项目结构

```
├── gui.py                  # PySide6 桌面界面
├── cli.py                  # 命令行入口
├── core/
│   ├── segmenter.py        # 核心切图引擎（OpenCV 智能边界 + 等分回退）
│   ├── exporter.py         # 输出优化（PNG/压缩/命名/建文件夹）
│   └── pipeline.py         # 端到端流水线
├── tests/
│   └── test_engine.py      # 自动化验证脚本
├── emoji_factory.spec      # PyInstaller 打包配置
├── requirements.txt        # Python 依赖
└── .github/workflows/
    └── build-windows.yml   # Windows 自动构建工作流
```

---

## 技术栈

- **Python 3.11** + **PySide6**（Qt6 桌面 GUI）
- **OpenCV**（智能九宫格边界检测）
- **Pillow**（PNG 输出优化与压缩）
- **PyInstaller**（打包为独立 exe）
- **GitHub Actions**（云端 Windows 构建机自动出包）

---

## 后续规划 (Roadmap)

- [ ] P1: 接入 OpenAI `gpt-image-1` API 生成九宫格大图
- [ ] P1: 热梗文字一键叠加到小图
- [ ] P2: 垫图角色一致性（上传人物照片保持风格统一）
- [ ] P2: AI 自动识别表情并配文案

---

## License

MIT
