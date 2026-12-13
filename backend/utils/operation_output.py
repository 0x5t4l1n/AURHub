import asyncio
from collections.abc import Callable
from contextvars import ContextVar

output_callback: ContextVar[Callable[[str], None] | None] = ContextVar("output_callback", default=None)
TRANSACTION_OPTIONS = {"-S", "-R", "-Syu"}
MAX_OUTPUT = 16_384


def streams_output(command: list[str]) -> bool:
    return output_callback.get() is not None and bool(TRANSACTION_OPTIONS.intersection(command))


async def read_output(process: asyncio.subprocess.Process, command: list[str]) -> tuple[bytes, bytes]:
    callback = output_callback.get()
    if callback is None or not streams_output(command):
        return await process.communicate()

    async def read(pipe: asyncio.StreamReader) -> bytes:
        tail = bytearray()
        while chunk := await pipe.read(4096):
            callback(chunk.decode("utf-8", errors="replace"))
            tail.extend(chunk)
            del tail[:-MAX_OUTPUT]
        return bytes(tail)

    stdout, stderr = await asyncio.gather(read(process.stdout), read(process.stderr))
    await process.wait()
    return stdout, stderr
