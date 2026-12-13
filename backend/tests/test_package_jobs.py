import asyncio
import unittest
from unittest.mock import patch

from api.routes import jobs
from utils.operation_output import output_callback


class PackageJobTests(unittest.IsolatedAsyncioTestCase):
    async def test_running_job_cannot_be_cancelled_and_queued_job_can(self):
        started = asyncio.Event()
        release = asyncio.Event()

        async def install(name):
            output_callback.get()(f"Installing {name}")
            started.set()
            await release.wait()
            return {"success": True, "message": "Complete"}

        try:
            with patch.object(jobs.packages, "install_package", side_effect=install) as mocked:
                first = await jobs.start_job(jobs.JobRequest(action="install", package="demo"))
                await asyncio.wait_for(started.wait(), 1)
                running = await jobs.read_job(first["id"])
                self.assertEqual(running["status"], "running")
                self.assertEqual(running["output"], "Installing demo")
                with self.assertRaises(jobs.HTTPException) as error:
                    await jobs.cancel_job(first["id"])
                self.assertEqual(error.exception.status_code, 409)

                second = await jobs.start_job(jobs.JobRequest(action="install", package="other"))
                cancelled = await jobs.cancel_job(second["id"])
                self.assertEqual(cancelled["status"], "cancelled")
                release.set()
                await asyncio.wait_for(jobs.get_job(first["id"]).task, 1)
                self.assertEqual((await jobs.read_job(first["id"]))["status"], "succeeded")
                mocked.assert_awaited_once_with("demo")
        finally:
            release.set()
            await jobs.shutdown()
