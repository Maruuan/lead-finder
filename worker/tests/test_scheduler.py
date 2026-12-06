from app.scheduler import Task, tick


def test_tick_runs_due_tasks_and_isolates_failures() -> None:
    calls: list[str] = []

    def ok() -> int:
        calls.append("ok")
        return 1

    def boom() -> int:
        calls.append("boom")
        raise RuntimeError("x")

    tasks = [Task("boom", boom, 60), Task("ok", ok, 10)]
    tick(tasks, 0)
    assert calls == ["boom", "ok"]  # failure in one task doesn't stop the next
    tick(tasks, 5)
    assert calls == ["boom", "ok"]  # nothing due
    tick(tasks, 10)
    assert calls == ["boom", "ok", "ok"]
