#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use std::{
    io::{BufRead, BufReader, Write},
    process::{Child, Command, Stdio},
    sync::{mpsc, Mutex},
    time::{Duration, Instant},
};
use tauri::{Manager, State, WebviewUrl, WebviewWindowBuilder};

#[derive(Default)]
struct Backend {
    child: Option<Child>,
    endpoint: Option<String>,
}
type Runtime = Mutex<Backend>;

fn service_endpoint(line: &str) -> Option<String> {
    let port = line
        .strip_prefix("SelfOS running at http://localhost:")?
        .parse::<u16>()
        .ok()?;
    (port > 0).then(|| format!("http://localhost:{port}/"))
}

fn stop(backend: &mut Backend) {
    if let Some(mut child) = backend.child.take() {
        if let Some(mut input) = child.stdin.take() {
            let _ = input.write_all(b"shutdown\n");
        }
        let deadline = Instant::now() + Duration::from_secs(8);
        loop {
            match child.try_wait() {
                Ok(Some(_)) => break,
                _ if Instant::now() >= deadline => {
                    let _ = child.kill();
                    let _ = child.wait();
                    break;
                }
                _ => std::thread::sleep(Duration::from_millis(50)),
            }
        }
    }
    backend.endpoint = None;
}

fn launch_backend(app: tauri::AppHandle, state: State<'_, Runtime>) -> Result<String, String> {
    let mut backend = state.lock().map_err(|_| "Local service unavailable")?;
    if let Some(ref mut child) = backend.child {
        if matches!(child.try_wait(), Ok(None)) {
            if let Some(ref url) = backend.endpoint {
                return Ok(url.clone());
            }
        }
    }
    stop(&mut backend);
    let directory = app
        .path()
        .app_data_dir()
        .map_err(|_| "Data directory unavailable")?;
    let root = directory.join("data");
    let port_file = directory.join("service-port");
    let preferred = std::fs::read_to_string(&port_file)
        .ok()
        .and_then(|p| p.trim().parse::<u16>().ok())
        .filter(|p| *p > 0)
        .unwrap_or(0);
    let ports = if preferred == 0 {
        vec![0]
    } else {
        vec![preferred, 0]
    };
    let binary = std::env::current_exe()
        .map_err(|_| "Application path unavailable")?
        .parent()
        .ok_or("Application path unavailable")?
        .join(if cfg!(windows) {
            "selfos-backend.exe"
        } else {
            "selfos-backend"
        });
    for port in ports {
        let mut command = Command::new(&binary);
        command
            .arg("--root")
            .arg(&root)
            .arg("--port")
            .arg(port.to_string())
            .arg("--no-browser")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(0x08000000);
        }
        let mut child = command
            .spawn()
            .map_err(|_| "Bundled local service could not start")?;
        let output = child
            .stdout
            .take()
            .ok_or("Local service output unavailable")?;
        let (sender, receiver) = mpsc::channel();
        std::thread::spawn(move || {
            for line in BufReader::new(output).lines().map_while(Result::ok) {
                if let Some(url) = service_endpoint(&line) {
                    let _ = sender.send(url);
                }
            }
        });
        backend.child = Some(child);
        match receiver.recv_timeout(Duration::from_secs(45)) {
            Ok(url) => {
                let port = url
                    .trim_start_matches("http://localhost:")
                    .trim_end_matches('/');
                let _ = std::fs::write(&port_file, port);
                backend.endpoint = Some(url.clone());
                return Ok(url);
            }
            Err(_) => {
                stop(&mut backend);
            }
        }
    }
    Err("Local service did not become ready".into())
}

#[cfg(test)]
mod tests {
    use super::service_endpoint;
    #[test]
    fn accepts_only_an_actual_loopback_port() {
        assert_eq!(
            service_endpoint("SelfOS running at http://localhost:49123"),
            Some("http://localhost:49123/".into())
        );
        for line in [
            "SelfOS running at http://localhost:0",
            "SelfOS running at http://localhost:65536",
            "SelfOS running at https://example.com:7070",
            "SelfOS running at http://localhost:7070/redirect",
            "SelfOS running at http://example.com:7070",
        ] {
            assert_eq!(service_endpoint(line), None);
        }
    }
}

#[tauri::command]
async fn start_backend(app: tauri::AppHandle) -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<Runtime>();
        launch_backend(app.clone(), state)
    })
    .await
    .map_err(|_| "Local service startup interrupted".to_string())?
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.set_focus();
            }
        }))
        .manage(Runtime::default())
        .invoke_handler(tauri::generate_handler![start_backend])
        .on_window_event(|window, event| {
            if window.label() == "main" && matches!(event, tauri::WindowEvent::Destroyed) {
                window.app_handle().exit(0);
            }
        })
        .setup(|app| {
            let handle = app.handle().clone();
            WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("SelfOS")
                .inner_size(1280.0, 900.0)
                .min_inner_size(800.0, 600.0)
                .on_navigation(move |url| {
                    let local_ui = url.scheme() == "tauri" && url.host_str() == Some("localhost")
                        || matches!(url.scheme(), "http" | "https")
                            && url.host_str() == Some("tauri.localhost");
                    let dev_ui = cfg!(debug_assertions)
                        && url.scheme() == "http"
                        && url.host_str() == Some("127.0.0.1")
                        && url.port() == Some(1420);
                    let state = handle.state::<Runtime>();
                    let backend_ui = state
                        .lock()
                        .ok()
                        .and_then(|b| b.endpoint.clone())
                        .is_some_and(|endpoint| url.as_str().starts_with(&endpoint));
                    local_ui || dev_ui || backend_ui
                })
                .build()?;
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("Unable to initialize SelfOS desktop");
    app.run(|handle, event| {
        if let tauri::RunEvent::Exit = event {
            if let Ok(mut backend) = handle.state::<Runtime>().lock() {
                stop(&mut backend);
            }
        }
    });
}
