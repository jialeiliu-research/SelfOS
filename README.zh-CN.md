# SelfOS

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[English](README.md) · [安全说明](SECURITY.md) · [贡献指南](CONTRIBUTING.md)

SelfOS 将你选定的 AI 对话和文档整理为本地、可追溯来源的知识工作区。先选择来源并预览小样本，再明确启动模型处理。你可以浏览整理后的知识，并查看对应原文。

![SelfOS 首页：初次使用的空白知识工作区](docs/images/homepage.png)

*首页截图展示初次使用的空数据状态。下方功能示例使用虚构数据与模拟 API 响应，不是一次真实模型运行。*

## 功能示例

### 选择对话和文档

导入中心集中展示对话来源、上传原文、处理状态与已保存工作。先预览有限样本，再启动整理。来源排除设置帮助控制模型操作使用的上下文。

![使用虚构花园规划对话与文档的导入中心](docs/images/import-center.png)

*选择来源，检查处理状态和已保存工作。*

### 浏览和搜索知识

搜索知识，按类别、项目、来源或日期筛选，并查看记录中的决策、阻塞问题与下一步。

![展示虚构阳台花园项目的知识搜索界面](docs/images/knowledge-search.png)

*查找项目，查看决策、阻塞问题和下一步。*

### 从知识记录查看原始来源

打开知识详情，在记录旁阅读原始来源，核对摘要背后的依据。

![知识详情与虚构花园规划原文](docs/images/knowledge-source.png)

*阅读知识记录背后的原文。*

### 明确启动处理，检查和恢复已保存工作

模型整理需要配置你自己的模型提供商。选择预览样本后，明确启动处理；选定上下文可能发送给该提供商。检查点与操作状态支持中断后的检查和恢复。详见[导入与恢复](docs/knowledge-import.md)及[模型设置](docs/model-settings.md)。

## 快速开始

需要 Python 3.10 或更高版本。从源码构建 React 界面还需要 Node.js 22 或更高版本；未构建前端的纯 Python 安装保留原界面。

    git clone https://github.com/jialeiliu-research/SelfOS.git
    cd SelfOS
    cd frontend
    npm ci
    npm run build
    cd ..
    python -m venv .venv

Windows（PowerShell）：

    .venv/Scripts/python.exe -m pip install -e .
    .venv/Scripts/python.exe -m selfos serve --root ./my-selfos --port 7070

macOS 或 Linux：

    .venv/bin/python -m pip install -e .
    .venv/bin/python -m selfos serve --root ./my-selfos --port 7070

打开 http://127.0.0.1:7070，按指引设置账户与来源。从空目录和小样本开始。参见[首次使用](docs/first-run-onboarding.md)及[虚构示例](examples/synthetic/README.md)。

使用期间保持终端运行，在该终端按 Ctrl+C 停止服务。添加 `--no-browser` 可避免自动打开浏览器。若 7070 端口已占用，指定其他 `--port` 并打开服务实际输出的地址；`--port 0` 会选择可用端口。SelfOS 支持单用户、本机回环地址部署，不是公共托管服务。

首次登录设置至少 12 个字符的密码。同一操作系统账户启动的 SelfOS 实例共享凭据，凭据不由 `--root` 隔离；新建知识库不会创建独立账户。升级时保留数据目录，每次重启使用同一绝对 `--root`。恢复密码时，使用启动服务的虚拟环境 Python 执行 `python -m selfos auth reset --root /path/to/my-selfos`。参见[认证说明](docs/authentication.md)。

## 开发与验证

工作区使用 React 实现检索与详情、问答、模型设置、导入、时间线、更正、知识关联、操作历史、定时整理、隐私与迁移、恢复、文档、原生来源、诊断和生活概览。在首页打开“工具”，记录相关操作位于知识详情中。打包 Python wheel 或桌面后端前请先构建前端。参见[前端开发说明](frontend/README.md)。

    python -m pip install -e . -r requirements-dev.txt
    python -m pytest --check-tier-inventory -m "not integration and not browser" -q
    python tools/test_publication_guard.py
    python tools/publication_guard.py --history HEAD

必需 CI 检查快速单元与契约测试及发布安全。重型集成和原生浏览器检查由独立的定时或手动工作流执行。参见[测试说明](docs/testing.md)与[架构](docs/backend-architecture.md)。
上述命令也应使用快速开始中虚拟环境的 Python。

在开发环境安装 Playwright 后，可重新生成截图：

    python tools/demo_screenshots.py --chrome "/path/to/chrome"

生成器拦截所有浏览器请求，使用临时空 vault，并将 PNG 与 SHA256 清单写入 docs/images/。截图来自打包界面，图片元数据会被移除。

## 隐私与范围

SelfOS 是本地 Python 应用。本地存储不等于静态加密。不要提交 vault、凭据、模型配置或运行记录。参见[隐私说明](docs/privacy-migration.md)与[发布规则](docs/PUBLICATION-POLICY.md)。模型表现取决于配置的提供商。截图是界面演示，不是模型质量或恢复能力的基准测试。

使用 MIT 许可证，见 [LICENSE](LICENSE)。
