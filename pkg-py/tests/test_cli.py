"""The command line: ``shidashi create`` and ``shidashi run``."""

from __future__ import annotations

import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from shidashi._cli import main


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _get(url: str, timeout: float) -> str:
    """The body of ``url`` once it answers 200, polling for up to ``timeout`` s."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                return response.read().decode("utf-8")
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.2)


def test_create_copies_the_template(tmp_path):
    dest = tmp_path / "mydashboard"
    assert main(["create", str(dest)]) == 0
    for name in [
        "app.py",
        "index.html",
        "modules.yaml",
        "modules/getstarted/module.py",
        "www/shidashi/js/index.js",
    ]:
        assert (dest / name).is_file(), name
    assert not list(dest.rglob("__pycache__"))


def test_create_into_an_empty_folder(tmp_path):
    assert main(["create", str(tmp_path)]) == 0
    assert (tmp_path / "app.py").is_file()


def test_create_refuses_a_non_empty_folder(tmp_path, capsys):
    (tmp_path / "notes.txt").write_text("keep me", encoding="utf-8")
    assert main(["create", str(tmp_path)]) == 1
    assert str(tmp_path) in capsys.readouterr().err
    assert not (tmp_path / "app.py").exists()


def test_run_needs_app_py(tmp_path, capsys):
    assert main(["run", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert "No app.py in" in err
    assert "shidashi create" in err


def test_run_serves_the_dashboard(tmp_path):
    dest = tmp_path / "d"
    assert main(["create", str(dest)]) == 0
    port = _free_port()
    log_path: Path = tmp_path / "run.log"
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "shidashi", "run", str(dest), "--port", str(port)],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            body = _get(f"http://127.0.0.1:{port}/", timeout=20)
        except OSError as error:
            raise AssertionError(log_path.read_text(encoding="utf-8")) from error
        finally:
            process.terminate()
            process.wait(timeout=10)
    assert "shidashi/js/index.js" in body
    assert 'shiny-module="getstarted"' in body
