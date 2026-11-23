"""`rca start`: both programs, each its own process, bound to 127.0.0.1 only (plan step 0, decision D11).

Waits until both answer GET /healthz, prints the two addresses, passes Ctrl-C to both, and if either dies stops the other
and exits with an error. A missing model variable is named once and never prompts (decision D9 P1).
"""

import asyncio
import os
import signal
import socket
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

import httpx

from rca.core.clock import Clock, RealClock
from rca.core.config import Settings

HOST = "127.0.0.1"
PROGRAMS = (  # name, ASGI app, the Settings field holding its port
    ("world", "rca.shop.app:app", "world_port"),
    ("investigator", "rca.console.app:app", "investigator_port"),
)
HEALTH_TIMEOUT_SECONDS = 30
POLL_SECONDS = 0.5


class ProcessLike(Protocol):
    def poll(self) -> int | None: ...
    def terminate(self) -> None: ...
    def kill(self) -> None: ...
    def wait(self, timeout: float | None = None) -> int: ...


@dataclass
class Running:
    name: str
    port: int
    process: ProcessLike

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}"


def command_for(module: str, port: int) -> list[str]:
    return [sys.executable, "-m", "uvicorn", module, "--host", HOST, "--port", str(port), "--log-level", "warning"]


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex((HOST, port)) == 0


async def wait_until_healthy(programs: Sequence[Running], clock: Clock, timeout: float = HEALTH_TIMEOUT_SECONDS) -> str | None:
    """None when every program answers /healthz; otherwise a sentence saying which one did not."""
    waited = 0.0
    async with httpx.AsyncClient(trust_env=False, timeout=2) as client:  # never route localhost through a proxy
        pending = list(programs)
        while pending and waited <= timeout:
            for program in list(pending):
                if program.process.poll() is not None:
                    return f"the {program.name} program stopped while starting (exit code {program.process.poll()})"
                try:
                    response = await client.get(f"{program.url}/healthz")
                    if response.status_code == 200:
                        pending.remove(program)
                except httpx.HTTPError:
                    pass
            if pending:
                await clock.sleep(0.2)
                waited += 0.2
    return None if not pending else f"the {pending[0].name} program did not answer /healthz within {timeout:.0f} seconds"


async def supervise(programs: Sequence[Running], clock: Clock, poll_seconds: float = POLL_SECONDS) -> Running:
    """Wait until any program exits and return it. (Ctrl-C arrives as a KeyboardInterrupt, not through here.)"""
    while True:
        for program in programs:
            if program.process.poll() is not None:
                return program
        await clock.sleep(poll_seconds)


def stop_all(programs: Sequence[Running], grace_seconds: float = 5) -> None:
    for program in programs:
        if program.process.poll() is None:
            program.process.terminate()
    for program in programs:
        try:
            program.process.wait(timeout=grace_seconds)
        except subprocess.TimeoutExpired:
            program.process.kill()
            program.process.wait()


def emit(line: str) -> None:
    """Print at once. Python buffers a pipe, which would hide the status lines until exit (for example under `| tee`)."""
    print(line, flush=True)


async def run(
    settings: Settings,
    clock: Clock | None = None,
    out: Callable[[str], None] = emit,
    spawn: Callable[..., ProcessLike] = subprocess.Popen,
) -> int:
    clock = clock or RealClock()
    busy = [f"port {getattr(settings, field)} ({name})" for name, _, field in PROGRAMS if port_in_use(getattr(settings, field))]
    if busy:
        out(
            f"Cannot start: already in use: {', '.join(busy)}. "
            "Stop the other program or set RCA_WORLD_PORT / RCA_INVESTIGATOR_PORT."
        )
        return 1

    env = {**os.environ, "RCA_DATA_DIR": str(settings.data_dir), "RCA_DEMO_MODE": "1" if settings.demo_mode else "0"}
    programs: list[Running] = []
    try:
        for name, module, field in PROGRAMS:
            port = getattr(settings, field)
            programs.append(Running(name, port, spawn(command_for(module, port), env=env)))
        problem = await wait_until_healthy(programs, clock)
        if problem:
            out(f"Cannot start: {problem}.")
            return 1
        out("Both programs are running (Ctrl-C stops both):")
        for program in programs:
            out(f"  {program.name:<13} {program.url}")
        if settings.demo_mode:
            out("Demo mode: the presenter can inject and reset incidents on the Demo controls page.")
        if not settings.llm_configured:
            out(
                "No model variables: " + " and ".join(settings.missing_llm_variables()) + " not set. "
                "Running without AI explanations (the evidence labels still work)."
            )
        died = await supervise(programs, clock)
        out(f"The {died.name} program stopped unexpectedly (exit code {died.process.poll()}); stopping the other.")
        return 1
    finally:
        stop_all(programs)


def _stop_like_ctrl_c(signum, frame) -> None:
    raise KeyboardInterrupt


def start(settings: Settings) -> int:
    """Run both programs until Ctrl-C or a `kill` (SIGTERM): either way both are stopped.

    A SIGTERM would otherwise end this process at once and leave the two programs running with no one to stop them."""
    previous = signal.signal(signal.SIGTERM, _stop_like_ctrl_c)
    try:
        return asyncio.run(run(settings))
    except KeyboardInterrupt:
        emit("Stopped both programs.")
        return 0
    finally:
        signal.signal(signal.SIGTERM, previous)
