"""Talks to the receiver of the patch server.

The receiver (srv/patches/receive in the infra repository) runs as the
forced command of an ssh key and reads its command from
SSH_ORIGINAL_COMMAND:

- has: reads sha256s from stdin, one per line, and prints those the
  store lacks.
- get [PATCH ...]: prints patches.ini, then each patch's patch.ini,
  versions.txt and files.txt, each as a line "<name> <size>" and its
  bytes; a missing file has size 0.
- publish SOURCE: reads a tar of the new objects and latest files on
  stdin and puts it in the store.

A target with no "/", such as "user@host", runs it through ssh. A
target with a "/" is a local data dir: the receiver named by
PATCHES_RECEIVE runs here with PATCHES_DATA set to it.
"""

import collections.abc
import os
import pathlib
import subprocess
import sys
from typing import BinaryIO

Writer = collections.abc.Callable[[BinaryIO], None]


class ReceiverError(Exception):
    """The receiver failed, or its answer does not parse. What it says
    on stderr goes to ours."""


def default_receiver() -> pathlib.Path:
    """Returns the receiver PATCHES_RECEIVE names."""
    if path := os.environ.get("PATCHES_RECEIVE"):
        return pathlib.Path(path)
    raise ReceiverError("a local target needs PATCHES_RECEIVE, the path of the receiver")


class Target:
    """The receiver of one server, or of a local data dir."""

    def __init__(self, target: str, receiver: pathlib.Path | None = None) -> None:
        if "/" not in target:
            self.argv = ["ssh", "-T", "-o", "BatchMode=yes", target]
            self.env = None
        else:
            self.argv = [sys.executable, "-I", str(receiver or default_receiver())]
            self.env = {**os.environ, "PATCHES_DATA": str(pathlib.Path(target).absolute())}

    def run(self, command: list[str], write: Writer) -> bytes:
        """Runs the receiver with command, feeds its stdin through write
        and returns its stdout. The receiver reads all of its stdin before
        it prints; what it says on stderr goes to ours."""
        argv = self.argv + ([" ".join(command)] if self.env is None else [])
        env = self.env if self.env is None else {**self.env, "SSH_ORIGINAL_COMMAND": " ".join(command)}
        with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as process:
            assert process.stdin is not None and process.stdout is not None
            try:
                write(process.stdin)
                process.stdin.close()
            except BrokenPipeError:
                pass
            out = process.stdout.read()
            if process.wait() != 0:
                # A publish that another one overtook is refused, and applies
                # cleanly when run again.
                again = "; if another publish ran meanwhile, run this one again" if command[0] == "publish" else ""
                raise ReceiverError(f"the receiver failed on {command[0]} (exit {process.returncode}){again}")
        return out

    def has(self, hashes: collections.abc.Iterable[str]) -> set[str]:
        """Returns those of hashes that the store lacks."""
        query = "".join(h + "\n" for h in hashes).encode()
        return set(self.run(["has"], lambda stdin: stdin.write(query)).decode().split())

    def get(self, patches: list[str]) -> dict[str, bytes]:
        """Returns patches.ini and <patch>/patch.ini, versions.txt and
        files.txt of each of patches, by those names."""
        out = self.run(["get", *patches], lambda stdin: None)
        files = {}
        while out:
            header, _, out = out.partition(b"\n")
            name, _, size = header.decode().rpartition(" ")
            if not size.isdigit() or len(out) < int(size):
                raise ReceiverError(f"get answered {header[:80]!r}, not <name> <size> and its bytes")
            files[name] = out[: int(size)]
            out = out[int(size) :]
        return files

    def publish(self, source: str, write: Writer) -> str:
        """Sends the tar that write writes; returns the receiver's report."""
        return self.run(["publish", source], write).decode()
