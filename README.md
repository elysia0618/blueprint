# 蓝图 · 大作业设计工作台

把一个课程大作业的想法，变成可以直接开工的八项设计。

## 它解决什么问题

周日晚上打开大作业要求，八项设计一片空白。大多数人的做法是直接让 AI 写代码，做到一半才发现范围铺得太大、数据表没设计过、AI 那一环说不清控制流，只能返工。

蓝图把这八项设计做成固定栏目，用三个追问逼出关键信息，再按栏起草，最后导出成文档。

## 运行方式

### 直接运行（需要 Python 3.10+）

```bash
pip install -r requirements.txt
python app.py
```

### 打包成 exe

```bash
python -m PyInstaller --noconfirm --clean --noconsole --name "蓝图" ^
  --add-data "web;web" ^
  --hidden-import webview.platforms.edgechromium ^
  --hidden-import clr_loader app.py
```

产物在 `dist/蓝图/`，整个文件夹拷走即可运行，目标机器不需要装 Python。

## 首次使用

1. 打开「设置」，填入大模型 API Key（默认对接智谱 `glm-4-flash`）
2. 回到「项目库」，点「新建项目」，写一句想法
3. 点「AI 共创」，回答三个追问
4. 逐栏点「让 AI 起草这一栏」，也可以完全手动写
5. 点「导出与自检」，导出文档并核对 15 项

没有 API Key 也能用，八项设计可以全部手写并导出，只是不能调用 AI。

## 目录结构

```
蓝图/
├── app.py              程序入口，创建窗口
├── backend/
│   ├── db.py           建表、连接、八栏定义
│   ├── logic.py        项目与栏目的增删改查
│   ├── api.py          暴露给前端的接口，统一错误包装
│   ├── llm.py          模型调用：超时、重试、错误分类
│   ├── assistant.py    AI 编排：三问控制流、按栏起草
│   ├── exporter.py     导出 docx / markdown
│   └── selfcheck.py    15 项提交前自检
├── web/
│   ├── index.html      七个界面
│   ├── css/style.css   视觉规范
│   └── js/app.js       前端逻辑
└── data/               SQLite 数据库（不进版本库）
```

## 数据存在哪

- 开发运行：`蓝图/data/blueprint.db`
- 打包运行：`%APPDATA%\蓝图\blueprint.db`

关掉再打开，数据都还在。

## 设计原则

- 目标用户写具体，不写「大学生」这种笼统说法
- 控制流在代码里，模型只负责措辞与起草
- AI 失败必须降级，不能卡死主线
- 导出内容要能直接贴进提交文档
