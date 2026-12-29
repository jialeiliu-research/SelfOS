# SelfOS React UI

React 19 + TypeScript + Vite. Python retains authentication, storage, model calls and import execution. The default homepage uses the compiled React UI; advanced tools remain at /legacy.

## Build and run

Use Node.js 22 or newer and Python 3.10 or newer. From the repository root:

    cd frontend
    npm ci
    npm run build
    cd ..
    python -m pip install .
    python -m selfos serve --root ./my-selfos --no-browser

Open the loopback address printed by the server. Build before packaging a wheel or the desktop backend. Generated bundles are packaged Python resources, excluded from Git. A Python-only checkout without bundles keeps the classic interface.

For development, run the backend on port 7070, then npm run dev in this directory and open http://127.0.0.1:1421. The loopback development proxy forwards authentication and APIs; this is a development server, not a public deployment.

Passwords and entered API keys are held in component memory; only language and theme use local storage. Model tests and import execution require explicit clicks. Preview makes no model calls. Reopen import to inspect or stop a background job. Corrections, timelines, privacy, scheduling and backups remain available through More tools.

## Browser verification

Install Playwright and its Chromium browser, then run python tools/verify_react.py from the repository root. SELFOS_TEST_CHROME can select an existing Chrome executable. The harness uses a temporary synthetic vault and a loopback simulated model, checks preview without model calls and two-session processing, validates original sources and citation revisions, and checks English desktop/Chinese mobile, model errors, login/logout and page errors. Its grounded answer text is simulated; citation and original-source validation use the actual backend. Generated evidence stays in the temporary directory.

## 中文

前端使用 React 19、TypeScript 和 Vite。Python 继续负责认证、数据存储、模型调用与导入执行。先在 frontend 目录运行 npm ci 和 npm run build，再回到项目根目录安装 Python 包并启动。默认首页为 React；尚未迁移的高级功能通过“更多工具”进入 /legacy。

生成的前端资源进入 Python 包，不提交到 Git。打包 wheel 或桌面后端前需要先构建前端；未构建的纯 Python 源码安装保留原界面。预览不调用模型，测试连接和开始整理都需要明确点击。语言和主题之外的数据不会写入浏览器本地存储。
