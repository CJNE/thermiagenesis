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
        # A cancelled executor future cannot stop blocking socket I/O. Keep the
        # caller's connection lock until the thread has closed its socket.
        await job
        raise
