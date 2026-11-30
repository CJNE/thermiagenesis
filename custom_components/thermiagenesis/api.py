"""Run the library's synchronous Modbus I/O outside Home Assistant's loop."""

import asyncio


async def async_call(hass, thermia, method, **kwargs):
    """Await a library operation in an executor and always close its socket.

    pythermiagenesis 0.1.8 exposes coroutines but uses blocking pyModbusTCP
    calls inside them. It has no public close method.
    """

    def call():
        try:
            return asyncio.run(method(**kwargs))
        finally:
            thermia._client.close()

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
