# SelfOS React UI

React 19 + TypeScript + Vite. Python retains authentication, storage, model calls and import execution. The homepage, record actions and Tools share the compiled React UI. Existing /legacy and /life bookmarks also use React when bundles are present.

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

Passwords and entered API keys are held in component memory; only language and theme use local storage. Model tests and import execution require explicit clicks. Preview makes no model calls. Tools provides documents, history/corrections, schedules, privacy/migration, import preferences/recovery, native sources, retention diagnostics, pending updates and life overview. Timelines, corrections and relationships also open from record details. Mutations and model operations preserve review and confirmation; exclusion and native-source selections are retained when ordinary source folders change.

## Browser verification

Install Playwright and its Chromium browser, then run python tools/verify_react.py from the repository root. SELFOS_TEST_CHROME can select an existing Chrome executable. The harness uses a temporary synthetic vault and a loopback simulated model, checks preview without model calls and two-session processing, validates original sources and citation revisions, and checks English desktop/Chinese mobile, model errors, login/logout and page errors. Its grounded answer text is simulated; citation and original-source validation use the actual backend. Generated evidence stays in the temporary directory.

## 中文

前端使用 React 19、TypeScript 和 Vite。Python 继续负责认证、数据存储、模型调用与导入执行。先在 frontend 目录运行 npm ci 和 npm run build，再回到项目根目录安装 Python 包并启动。首页、详情操作和“工具”统一使用 React；构建存在时，旧的 /legacy 与 /life 书签也使用 React。

生成的前端资源进入 Python 包，不提交到 Git。打包 wheel 或桌面后端前需要先构建前端；未构建的纯 Python 源码安装保留原界面。预览不调用模型，测试连接和开始整理都需要明确点击。语言和主题之外的数据不会写入浏览器本地存储。
