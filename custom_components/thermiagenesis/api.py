"""Run the library's synchronous Modbus I/O outside Home Assistant's loop."""

import asyncio


async def async_call(hass, method, **kwargs):
    """Run blocking library coroutines off-loop; the library closes its socket."""

    def call():
        return asyncio.run(method(**kwargs))

    job = hass.async_add_executor_job(call)
    try:
        return await asyncio.shield(job)
    except asyncio.CancelledError:
        # Cancelling a task cannot stop blocking socket I/O. Shield cleanup
        # from repeated cancellation so the caller keeps its connection lock.
        while not job.done():
            try:
                await asyncio.shield(job)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if not job.cancelled():
            # Retrieve a worker failure without replacing the cancellation.
            job.exception()
        raise
