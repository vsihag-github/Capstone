"""The launcher's supervision logic, tested with fake processes and a fake clock (no real programs start here)."""
import socket
import subprocess

from rca import launcher
from rca.core.config import Settings


class FakeProcess:
    def __init__(self, exit_code=None, stubborn=False):
        self.exit_code, self.stubborn = exit_code, stubborn
        self.terminated = self.killed = False

    def poll(self):
        return self.exit_code

    def terminate(self):
        self.terminated = True
        if not self.stubborn:
            self.exit_code = 0

    def kill(self):
        self.killed, self.exit_code = True, -9

    def wait(self, timeout=None):
        if self.exit_code is None:
            raise subprocess.TimeoutExpired("fake", timeout)
        return self.exit_code


def programs(*procs):
    names = ("world", "investigator")
    return [launcher.Running(name, 8100 + i, proc) for i, (name, proc) in enumerate(zip(names, procs, strict=False))]


def test_programs_are_started_on_localhost_only():
    for _, module, _ in launcher.PROGRAMS:
        command = launcher.command_for(module, 8100)
        assert command[command.index("--host") + 1] == "127.0.0.1"
        assert "0.0.0.0" not in command


async def test_supervise_returns_the_program_that_died(fake_clock):
    world, investigator = FakeProcess(), FakeProcess()
    running = programs(world, investigator)
    import asyncio

    watcher = asyncio.create_task(launcher.supervise(running, fake_clock))
    await asyncio.sleep(0)
    assert not watcher.done()
    investigator.exit_code = 3
    await fake_clock.advance_settled(1)
    assert (await watcher).name == "investigator"


def test_stop_all_stops_the_survivor_and_kills_a_stubborn_one():
    polite, stubborn = FakeProcess(), FakeProcess(stubborn=True)
    launcher.stop_all(programs(polite, stubborn), grace_seconds=0)
    assert polite.terminated and not polite.killed
    assert stubborn.terminated and stubborn.killed


def test_stop_all_leaves_an_already_dead_program_alone():
    dead = FakeProcess(exit_code=1)
    launcher.stop_all(programs(dead), grace_seconds=0)
    assert not dead.terminated


async def test_a_port_that_is_taken_stops_the_launcher_before_anything_starts(fake_clock):
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]
        said = []

        def must_not_spawn(*_a, **_k):
            raise AssertionError("nothing should start when a port is taken")

        code = await launcher.run(Settings(world_port=port, investigator_port=0), fake_clock, said.append, must_not_spawn)
    assert code == 1 and any(f"port {port}" in line for line in said)


async def test_a_program_that_dies_while_starting_is_reported(fake_clock):
    said = []
    code = await launcher.run(Settings(world_port=0, investigator_port=0), fake_clock, said.append,
                              lambda *_a, **_k: FakeProcess(exit_code=2))
    assert code == 1 and any("stopped while starting" in line and "exit code 2" in line for line in said)


def test_a_port_with_nothing_listening_is_not_reported_in_use():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]  # bound but never listening, so nothing accepts connections
    assert launcher.port_in_use(port) is False
