"""Missing report fonts fail closed, and the render queue stays bounded."""
import asyncio
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from fastapi import HTTPException

from portal import report_runtime

ROOT = Path(__file__).resolve().parents[1]


def _import_engine(env_overrides):
    env = {k: v for k, v in os.environ.items() if not k.startswith("FONT_")}
    env.update(env_overrides)
    code = ("from reportlab.pdfbase import pdfmetrics\n"
            "import portal.pdf_engine.report\n"
            "print(pdfmetrics.getFont('Ser').face.filename)\n")
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=60)


def test_missing_report_font_fails_closed(tmp_path):
    result = _import_engine({"FONT_SER": str(tmp_path / "absent-font.ttf")})
    assert result.returncode != 0
    assert "TTFError" in result.stderr and "absent-font.ttf" in result.stderr


def test_bundled_report_font_loads():
    result = _import_engine({})
    assert result.returncode == 0, result.stderr
    assert "LiberationSerif-Regular.ttf" in result.stdout


@pytest.fixture
def one_slot(monkeypatch):
    monkeypatch.setattr(report_runtime, "_slots", threading.BoundedSemaphore(1))
    monkeypatch.setattr(report_runtime, "_waiting", 0)


async def _until(check):
    for _ in range(500):
        if check():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not reached")


def test_full_render_queue_rejects_then_drains(one_slot):
    async def scenario():
        release = threading.Event()
        ran = []
        first = asyncio.create_task(report_runtime.run_render(release.wait, 20))
        await asyncio.sleep(0)
        try:
            waiting = [asyncio.create_task(report_runtime.run_render(ran.append, i))
                       for i in range(report_runtime.MAX_WAITING)]
            await _until(lambda: report_runtime._waiting == report_runtime.MAX_WAITING)
            with pytest.raises(HTTPException) as full:
                await report_runtime.run_render(ran.append, "rejected")
            assert full.value.status_code == 503
            assert report_runtime._waiting == report_runtime.MAX_WAITING

            waiting[0].cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiting[0]
            assert report_runtime._waiting == report_runtime.MAX_WAITING - 1
            waiting[0] = asyncio.create_task(report_runtime.run_render(ran.append, "again"))
            await _until(lambda: report_runtime._waiting == report_runtime.MAX_WAITING)
            assert ran == []
        finally:
            release.set()
        await asyncio.wait_for(asyncio.gather(first, *waiting), 20)
        assert sorted(map(str, ran)) == sorted(["again", *map(str, range(1, report_runtime.MAX_WAITING))])
        assert report_runtime._waiting == 0
        assert await report_runtime.run_render(lambda: "free") == "free"

    asyncio.run(scenario())


def test_render_wait_timeout_frees_queue_place(one_slot):
    async def scenario():
        loop = asyncio.get_running_loop()
        real = loop.time
        assert report_runtime._slots.acquire(blocking=False)
        task = asyncio.create_task(report_runtime.run_render(lambda: None))
        await _until(lambda: report_runtime._waiting == 1)
        loop.time = lambda: real() + 181
        try:
            with pytest.raises(HTTPException) as busy:
                await task
        finally:
            del loop.time
            report_runtime._slots.release()
        assert busy.value.status_code == 503
        assert report_runtime._waiting == 0

    asyncio.run(scenario())


def test_failed_render_releases_slot(one_slot):
    async def scenario():
        with pytest.raises(ZeroDivisionError):
            await report_runtime.run_render(lambda: 1 / 0)
        assert await asyncio.wait_for(report_runtime.run_render(lambda: 2), 5) == 2

    asyncio.run(scenario())
