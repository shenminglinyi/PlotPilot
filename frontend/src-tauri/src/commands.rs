//! 管理桌面后端的启动、状态查询、重启和更新前关闭。

use crate::backend::BackendManager;
use std::sync::Mutex;
use std::time::Duration;
use tauri::State;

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
    tokio::time::sleep(Duration::from_secs(2)).await;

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

/// 后端状态返回结构
#[derive(serde::Serialize, Clone)]
pub struct BackendStatus {
    running: bool,
    port: u16,
}
