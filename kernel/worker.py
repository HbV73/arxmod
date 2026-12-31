import asyncio
import signal

from kernel.app import create_app


async def run():
    app = create_app()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    async with app.router.lifespan_context(app):
        if not hasattr(app.state, "jobs"):
            raise RuntimeError("Enable jobs first")
        print("ArxMod worker ready", flush=True)
        while not stop.is_set():
            if not await app.state.jobs.run_one():
                await asyncio.sleep(0.5)


if __name__ == "__main__":
    asyncio.run(run())
