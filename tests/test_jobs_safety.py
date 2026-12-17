import asyncio
import logging
from uuid import uuid4

import pytest
from sqlalchemy.exc import StatementError

from app.core.database import engine
from app.services import agent
from app.tasks import jobs


class Claimed:
    def first(self):
        return "agent", {"task": "synthetic"}


def private_database_error():
    return StatementError("private-key", "UPDATE jobs SET result=:payload", {"payload": "private-note"}, RuntimeError("private-key"))


@pytest.mark.parametrize("phase", ["claim", "finalize", "cancel_finalize"])
def test_database_errors_in_background_job_are_contained_and_redacted(monkeypatch, caplog, phase):
    class Session:
        def __init__(self, sequence):
            self.sequence = sequence
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        def begin(self):
            return self
        async def execute(self, statement):
            if phase == "claim" or self.sequence > 1:
                raise private_database_error()
            return Claimed()
    calls = 0
    def factory():
        nonlocal calls
        calls += 1
        return Session(calls)
    entered = None
    async def completed(**kwargs):
        if phase == "cancel_finalize":
            entered.set()
            await asyncio.sleep(30)
        return {"status": "done", "steps": [], "result": "synthetic", "citations": []}
    monkeypatch.setattr(jobs, "SessionFactory", factory)
    monkeypatch.setattr(agent, "run_agent", completed)
    identifier = str(uuid4())
    async def execute():
        nonlocal entered
        if phase != "cancel_finalize":
            return await jobs.execute_job(identifier)
        entered = asyncio.Event()
        running = asyncio.create_task(jobs.execute_job(identifier))
        await asyncio.wait_for(entered.wait(), timeout=2)
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running
    with caplog.at_level(logging.WARNING, logger="app.tasks.jobs"):
        assert asyncio.run(execute()) is None
    assert caplog.records, "database failure should have a safe diagnostic"
    assert "private-note" not in caplog.text and "private-key" not in caplog.text
    assert identifier in caplog.text and "StatementError" in caplog.text
    assert all(record.exc_info is None for record in caplog.records)


def test_database_engine_hides_bound_parameters():
    assert engine.sync_engine.hide_parameters is True
