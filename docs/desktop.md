# Desktop / 桌面版

SelfOS now includes a Tauri 2 + Rust desktop launcher with a React/TypeScript startup screen. The launcher starts the bundled Python service on an available loopback port and opens the existing SelfOS interface in a native window. It retains the current AI, import and knowledge workflows; the knowledge interface has not been rewritten in React.

SelfOS 增加了 Tauri 2 + Rust 桌面启动器和 React/TypeScript 启动页面。应用自动在可用回环端口启动随包提供的 Python 服务，并在桌面窗口中打开现有 SelfOS 界面。现有 AI、导入和知识流程继续使用；知识主界面尚未重写为 React。

## Supported targets / 支持范围

- Windows x64: NSIS installer; Microsoft WebView2 is required (installer can install it).
- macOS Apple Silicon (M series): DMG. macOS Intel builds are not provided.

The first builds are unsigned. They are development builds, not an Apple-notarized or Windows-signed release. GitHub Actions artifacts require a GitHub login to download; publishing a release is a separate step. Successful compilation does not replace native interactive testing.

首批构建没有代码签名，属于开发版本；尚未完成 Apple 公证或 Windows 签名。下载 GitHub Actions 构建产物需要 GitHub 登录，正式 Release 另行发布。编译成功不能替代原生交互测试。

## Data and lifecycle / 数据与进程

The desktop application uses the platform application-data directory for `io.github.jialeiliuresearch.selfos`, with knowledge stored under its `data` subdirectory. It does not automatically move or overwrite another deployment's vault. Authentication follows the existing SelfOS account storage for the OS user. Closing the desktop application requests a cooperative service shutdown; if it stalls for eight seconds, the launcher terminates its child. Keep backups before upgrades. A crashed parent closes the service's input pipe, also requesting shutdown.

桌面应用使用系统应用数据目录 `io.github.jialeiliuresearch.selfos`，知识保存于其中的 `data` 子目录。不会自动迁移或覆盖另一部署的知识库；账户凭据沿用 SelfOS 当前操作系统账户的存储规则。关闭应用会请求服务协作退出；若八秒仍未退出才终止子进程。应用异常退出时，输入管道关闭也会请求服务退出。升级前保留备份。

The launcher does not provide arbitrary shell commands or native capabilities to the loopback knowledge page. Navigation stays within the local app and its own service origin. Model-backed operations still require your explicit action and provider configuration.

The launcher remembers its service port and reuses it when available, keeping the browser origin stable for language and theme preferences. If another process occupies that port, it selects and remembers a new one.

启动器不向知识页面提供任意命令执行或原生权限；窗口导航限定于本地应用和自身服务地址。模型操作仍需要明确启动并配置供应商。

启动器记住服务端口并在可用时复用，使语言和主题偏好的浏览器存储保持稳定；若端口被其他进程占用，则选择并记住新的端口。

## Native build / 本机构建

Use Node 22, Rust stable, Python 3.11, and [Tauri's native platform prerequisites](https://v2.tauri.app/start/prerequisites/). Run from the repository root on the target OS:

    python -m pip install . 'pyinstaller>=6.18,<7'
    python desktop/build_backend.py --target x86_64-pc-windows-msvc
    cd desktop
    npm ci
    npm run tauri -- icon icon.svg --output src-tauri/icons
    npm run tauri -- build --target x86_64-pc-windows-msvc --bundles nsis

On Apple Silicon replace the target with `aarch64-apple-darwin` and the bundle with `dmg`. Use a virtual environment for Python. The sidecar must be built natively because PyInstaller does not cross-compile. The `Desktop builds` Actions workflow performs both builds and checks actual service startup, first-run authentication and shutdown without model calls.

Apple Silicon 使用 `aarch64-apple-darwin` 目标和 `dmg` 包格式。Python 使用虚拟环境。PyInstaller 不支持跨系统编译，所以服务必须在目标系统构建。`Desktop builds` 工作流构建两个版本，并在不调用模型的情况下检查服务启动、首次账户状态及退出。
