//! Tauri IPC 命令 —— 前端通过 invoke 调用这些函数
//!
//! 这些命令暴露给 Vue3 前端，用于：
//!   - 查询后端端口
//!   - 查询后端状态
//!   - 重启后端
//!   - 打开外部浏览器
//!   - 打开开发者工具

use crate::backend::BackendManager;
use std::sync::Mutex;
use std::time::Duration;
use tauri::{Manager, State};

/// 获取后端端口号（前端需要这个来构造 API 请求地址）
///
/// 必须来自 `BackendManager`：`spawn_only` 成功后即写入真实端口。
/// 历史遗留的独立 `State<Mutex<u16>>` 仅在 `wait_for_ready` 成功后才更新，
/// 会导致健康检查稍慢或失败时 IPC 恒为 0，前端误回退到固定端口。
#[tauri::command]
pub fn get_backend_port(manager: State<'_, Mutex<BackendManager>>) -> Result<u16, String> {
    let mgr = manager.lock().map_err(|e| e.to_string())?;
    Ok(mgr.get_port())
}

/// 只在子进程已退出时补启动。与更新用的 restart_backend 不同，重连不终止存活的进程。
#[tauri::command]
pub async fn ensure_backend_started(
    manager: State<'_, Mutex<BackendManager>>,
) -> Result<u16, String> {
    let mut mgr = manager.lock().map_err(|e| e.to_string())?;
    mgr.ensure_started()
}

/// 获取后端运行状态
#[tauri::command]
pub fn get_backend_status(
    manager: State<'_, Mutex<BackendManager>>,
) -> Result<BackendStatus, String> {
    let mgr = manager.lock().map_err(|e| e.to_string())?;
    Ok(BackendStatus {
        running: mgr.is_running(),
        port: mgr.get_port(),
    })
}

/// 重启后端
#[tauri::command]
pub async fn restart_backend(manager: State<'_, Mutex<BackendManager>>) -> Result<u16, String> {
    // 先停旧的
    {
        let mgr = manager.lock().map_err(|e| e.to_string())?;
        mgr.terminate();
    }
    // 给一点时间释放端口
    tokio::time::sleep(std::time::Duration::from_secs(2)).await;

    // 再启动新的
    let mut mgr = manager.lock().map_err(|e| e.to_string())?;
    mgr.start_and_wait(120)
}

/// 安装更新前先让数据库完成 checkpoint，并优雅关闭冻结后端。
#[tauri::command]
pub fn prepare_for_update(manager: State<'_, Mutex<BackendManager>>) -> Result<(), String> {
    let mgr = manager.lock().map_err(|e| e.to_string())?;
    mgr.graceful_shutdown(Duration::from_secs(5));
    Ok(())
}

/// 在系统浏览器中打开 URL
#[tauri::command]
pub fn open_in_browser(url: String) -> Result<(), String> {
    let trimmed = url.trim();
    if trimmed != url || trimmed.chars().any(|ch| ch.is_control()) {
        return Err("URL 含非法空白或控制字符".to_string());
    }
    let lower = trimmed.to_ascii_lowercase();
    if !(lower.starts_with("https://") || lower.starts_with("http://")) {
        return Err("仅允许打开 http/https URL".to_string());
    }
    webbrowser::open(&url).map_err(|e| format!("打开浏览器失败: {}", e))
}

/// 🔥 打开开发者工具（F12 或前端调用）
#[tauri::command]
pub fn toggle_devtools(app: tauri::AppHandle) -> Result<(), String> {
    #[cfg(debug_assertions)]
    {
        if let Some(win) = app.get_webview_window("main") {
            if win.is_devtools_open() {
                win.close_devtools();
            } else {
                win.open_devtools();
            }
        }
        Ok(())
    }

    #[cfg(not(debug_assertions))]
    {
        let _ = app;
        Err("生产构建不开放开发者工具".to_string())
    }
}

/// 运行安装流程
#[tauri::command]
pub fn run_installation(
    manager: State<'_, Mutex<BackendManager>>,
) -> Result<InstallationStatus, String> {
    let mgr = manager.lock().map_err(|e| e.to_string())?;

    // 检查是否需要安装
    let python_path = mgr.find_python();
    let needs_install = python_path.is_none();

    // 尝试提取内嵌 Python
    let embedded_extracted = if needs_install {
        if let Ok(resource_dir) = mgr._app_handle.path().resource_dir() {
            let zip_path = resource_dir.join("python-3.14.5-embed-amd64.zip");
            if zip_path.exists() {
                let target_python = mgr.project_root.join("tools/python_embed/python.exe");
                mgr.extract_python_from_zip(&zip_path, &target_python)
                    .is_ok()
            } else {
                false
            }
        } else {
            false
        }
    } else {
        true
    };

    Ok(InstallationStatus {
        needs_install: !embedded_extracted,
        python_available: python_path.is_some() || embedded_extracted,
        embedded_extracted,
        python_path: python_path.map(|p| p.to_string_lossy().to_string()),
    })
}

/// 检查环境状态
#[tauri::command]
pub fn check_environment(
    manager: State<'_, Mutex<BackendManager>>,
) -> Result<EnvironmentInfo, String> {
    let mgr = manager.lock().map_err(|e| e.to_string())?;

    let python_available = mgr.find_python().is_some();
    let has_embedded = {
        if let Ok(resource_dir) = mgr._app_handle.path().resource_dir() {
            resource_dir.join("python-3.14.5-embed-amd64.zip").exists()
                || resource_dir.join("python_embed").exists()
        } else {
            false
        }
    };

    let project_root = mgr.project_root.to_string_lossy().to_string();

    Ok(EnvironmentInfo {
        python_available,
        has_embedded_python: has_embedded,
        project_root,
    })
}

/// 手动提取内嵌 Python
#[tauri::command]
pub fn extract_embedded_python(manager: State<'_, Mutex<BackendManager>>) -> Result<bool, String> {
    let mgr = manager.lock().map_err(|e| e.to_string())?;

    if let Ok(resource_dir) = mgr._app_handle.path().resource_dir() {
        let zip_path = resource_dir.join("python-3.14.5-embed-amd64.zip");
        let target_python = mgr.project_root.join("tools/python_embed/python.exe");

        if zip_path.exists() {
            match mgr.extract_python_from_zip(&zip_path, &target_python) {
                Ok(()) => Ok(true),
                Err(e) => Err(e),
            }
        } else {
            Err("未找到内嵌 Python zip 文件".to_string())
        }
    } else {
        Err("无法访问资源目录".to_string())
    }
}

/// 后端状态返回结构
#[derive(serde::Serialize, Clone)]
pub struct BackendStatus {
    running: bool,
    port: u16,
}

/// 安装状态返回结构
#[derive(serde::Serialize, Clone)]
pub struct InstallationStatus {
    needs_install: bool,
    python_available: bool,
    embedded_extracted: bool,
    python_path: Option<String>,
}

/// 环境信息返回结构
#[derive(serde::Serialize, Clone)]
pub struct EnvironmentInfo {
    python_available: bool,
    has_embedded_python: bool,
    project_root: String,
}
