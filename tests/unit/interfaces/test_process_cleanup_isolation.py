"""Startup must only manage processes created by the current instance."""


def test_no_global_process_cleanup_entry():
    from interfaces import daemon_manager
    assert not hasattr(daemon_manager, "cleanup_orphan_python_processes")
    assert not hasattr(daemon_manager.AutopilotDaemonManager, "cleanup_orphans")
