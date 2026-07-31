from app.tasks.system import system_ping


def test_system_ping_task() -> None:
    result = system_ping.apply().get(timeout=1)

    assert result == {"status": "ok", "service": "worker"}
