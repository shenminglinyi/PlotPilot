"""Interleave model activity with existing SSE payloads without touching their text."""
import asyncio
from contextlib import aclosing

from fastapi.responses import StreamingResponse

from application.ai.thinking_status import observe_thinking


def thinking_frame(active: bool) -> str:
    return 'event: thinking\ndata: {"active":' + ('true' if active else 'false') + '}\n\n'


async def with_thinking(source):
    # Keep all __anext__ calls in one context (tracing scopes may span yields).
    # Backpressure applies to text. State transitions only carry a boolean.
    events = asyncio.Queue()
    ready = asyncio.Event()
    ready.set()
    count = 0

    def signal(active):
        nonlocal count
        count += 1 if active else -1
        if count == int(active):
            events.put_nowait(thinking_frame(active))

    async def produce():
        try:
            with observe_thinking(signal):
                async with aclosing(source):
                    async for item in source:
                        ready.clear()
                        events.put_nowait(item)
                        await ready.wait()
        finally:
            events.put_nowait(None)

    task = asyncio.create_task(produce())
    try:
        while (item := await events.get()) is not None:
            yield item
            ready.set()
        await task
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


class GenerationResponse(StreamingResponse):
    def __init__(self, content, **kwargs):
        super().__init__(with_thinking(content), **kwargs)
