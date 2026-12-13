import asyncio
from collections.abc import Mapping
from utils.operation_output import read_output, streams_output


async def run_command(
    args: list[str],
    timeout: int | None = 30,
    *,
    env: Mapping[str, str] | None = None,
) -> tuple[str, str, int]:
    """Execute an argument list and reap the process before returning."""
    try:
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
    except OSError as exc:
        return "", str(exc), -1

    if streams_output(args):
        timeout = None
    completion = asyncio.create_task(read_output(process, args))
    try:
        stdout, stderr = await asyncio.wait_for(asyncio.shield(completion), timeout)
    except (TimeoutError, asyncio.CancelledError) as exc:
        if timeout is not None and process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
        await completion
        if isinstance(exc, asyncio.CancelledError):
            raise
        return "", "Command timed out", -1

    return (
        stdout.decode("utf-8", errors="replace"),
        stderr.decode("utf-8", errors="replace"),
        process.returncode,
    )
