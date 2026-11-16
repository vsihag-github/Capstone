"""`rca start` for real: both programs come up, answer /healthz, never ask for a key, and Ctrl-C stops both.

These start actual processes, so they are the slowest tests in the project; POSIX signals are used to stop them.
"""

import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time

import httpx
import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="uses POSIX signals to stop the launcher")


def healthy(port: int) -> bool:
    try:
        return httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=1, trust_env=False).status_code == 200
    except httpx.HTTPError:
        return False


def listening(port: int) -> bool:
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) == 0


def wait_for(condition, seconds=40):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.2)
    return False


class Output:
    """Collects the launcher's output on a thread, so a test can wait for a particular line."""

    def __init__(self, process):
        self.lines: list[str] = []
        self._thread = threading.Thread(target=lambda: [self.lines.append(line) for line in process.stdout], daemon=True)
        self._thread.start()

    @property
    def text(self) -> str:
        return "".join(self.lines)

    def finished(self, process, seconds=30) -> str:
        process.wait(timeout=seconds)
        self._thread.join(timeout=5)
        return self.text


@pytest.fixture
def launcher(free_ports, tmp_path):
    """A running `rca start`, with no model variables, ports of our choosing, and no keyboard to ask for a key on."""
    ports = (free_ports(), free_ports())
    env = {k: v for k, v in os.environ.items() if k not in ("LLM_API_KEY", "LLM_BASE_URL")}
    env.update(RCA_WORLD_PORT=str(ports[0]), RCA_INVESTIGATOR_PORT=str(ports[1]))
    process = subprocess.Popen(
        [sys.executable, "-m", "rca.cli", "start", "--data-dir", str(tmp_path / "data")],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        # A job started with `&` in a script has SIGINT ignored, and a child inherits that: Python then never installs its
        # Ctrl-C handler and the launcher cannot be stopped that way. The test is about Ctrl-C, so it asks for the default.
        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
    )
    yield process, ports, Output(process)
    if process.poll() is None:
        process.terminate()  # a SIGKILL would leave the two programs running, with no one to stop them
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
    process.wait()


def test_both_programs_start_and_ctrl_c_stops_both(launcher):
    process, (world, investigator), output = launcher
    assert wait_for(lambda: "Both programs are running" in output.text), "the programs did not come up:\n" + output.text
    assert httpx.get(f"http://127.0.0.1:{world}/healthz", trust_env=False).json()["program"] == "world"
    assert httpx.get(f"http://127.0.0.1:{investigator}/healthz", trust_env=False).json()["program"] == "investigator"

    process.send_signal(signal.SIGINT)
    text = output.finished(process)
    assert process.returncode == 0
    assert wait_for(lambda: not listening(world) and not listening(investigator), seconds=10), "a program kept running"
    assert f"127.0.0.1:{world}" in text
    assert text.count("LLM_API_KEY and LLM_BASE_URL not set") == 1  # named once, and it carried on


def test_a_kill_signal_stops_both_programs_too(launcher):
    """`kill <pid>` (SIGTERM) must not leave the programs running: this once orphaned them after a failed run."""
    process, (world, investigator), output = launcher
    assert wait_for(lambda: "Both programs are running" in output.text), "the programs did not come up:\n" + output.text
    process.send_signal(signal.SIGTERM)
    text = output.finished(process)
    assert process.returncode == 0 and "Stopped both programs" in text
    assert wait_for(lambda: not listening(world) and not listening(investigator), seconds=10), "a program kept running"


@pytest.mark.skipif(shutil.which("lsof") is None, reason="needs lsof to find a program's process")
def test_if_one_program_dies_the_other_is_stopped_and_the_launcher_fails(launcher):
    process, (world, investigator), output = launcher
    assert wait_for(lambda: "Both programs are running" in output.text), "the programs did not come up:\n" + output.text
    pid = int(subprocess.run(["lsof", "-ti", f":{world}", "-sTCP:LISTEN"], capture_output=True, text=True).stdout.split()[0])
    os.kill(pid, signal.SIGKILL)

    text = output.finished(process)
    assert process.returncode == 1
    assert "stopped unexpectedly" in text
    assert wait_for(lambda: not listening(investigator), seconds=10), "the surviving program was left running"
