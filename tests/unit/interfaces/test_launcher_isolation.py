import socket

import pytest

import cli
from scripts.install import utils


def test_cli_leaves_existing_listener_alone(monkeypatch):
    calls = []
    monkeypatch.setattr("uvicorn.run", lambda *a, **kw: calls.append("server"))
    monkeypatch.setattr("subprocess.run", lambda *a, **kw: calls.append("external process"))
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
        with pytest.raises(SystemExit) as error:
            cli.main(["serve", "--port", str(port)])
        assert error.value.code == 2
        assert calls == []
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            pass


def test_launcher_skips_busy_ports_and_fails_if_exhausted(monkeypatch):
    monkeypatch.setattr(utils, "port_in_use", lambda port: port in {8005, 8006})
    assert utils.find_free_port(8005) == 8007
    with pytest.raises(OSError):
        utils.find_free_port(8005, max_try=2)


def test_stopping_old_launcher_preserves_new_lock(tmp_path):
    utils.write_lock(123, 8005, tmp_path)
    utils.remove_lock(proj_dir=tmp_path, owner_pid=999)
    assert utils.read_lock(tmp_path) == (123, 8005)
    utils.remove_lock(proj_dir=tmp_path, owner_pid=123)
    assert utils.read_lock(tmp_path) is None


def test_standalone_launcher_reads_bundled_requirements_and_keeps_state_outside(tmp_path, monkeypatch):
    launcher = tmp_path / "plotpilot"
    bundle = launcher / "_internal"
    bundle.mkdir(parents=True)
    (bundle / "requirements.txt").write_text("-r requirements-nsis.txt")
    (bundle / "requirements-nsis.txt").write_text("httpx==0.27.0")
    monkeypatch.setattr(utils.sys, "frozen", True, raising=False)
    monkeypatch.setattr(utils.sys, "executable", str(launcher / "plotpilot.exe"))
    monkeypatch.setattr(utils.sys, "_MEIPASS", str(bundle), raising=False)

    assert utils.get_requirements_dir() == str(bundle)
    assert utils.get_proj_dir() == str(launcher)
    assert utils.get_log_dir() == str(launcher / "logs")


def test_source_launcher_reads_requirements_from_project(monkeypatch):
    monkeypatch.delattr(utils.sys, "_MEIPASS", raising=False)
    assert utils.get_requirements_dir() == utils.get_proj_dir()
