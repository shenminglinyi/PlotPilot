"""Per-request activity only. No reasoning text is copied into application events."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from typing import Callable

_listener: ContextVar[Callable[[bool], None] | None] = ContextVar("thinking_listener", default=None)


@contextmanager
def observe_thinking(listener: Callable[[bool], None]):
    token = _listener.set(listener)
    try:
        yield
    finally:
        _listener.reset(token)


def report_thinking():
    listener = _listener.get()
    if listener:
        listener(True)


_TAGS = {
    "<think>": "</think>",
    "<think|>": "</think|>",
    "<thinking>": "</thinking>",
    "<redacted_reasoning>": "</redacted_reasoning>",
    "[thinking]": "[/thinking]",
}


class _InlineFilter:
    """Retain only a possible split delimiter, never a growing thought buffer."""
    pending = ""
    closing = ""

    def feed(self, part: str):
        text = self.pending + part
        self.pending = ""
        while text:
            markers = (self.closing,) if self.closing else _TAGS
            matches = ((text.find(tag), tag) for tag in markers)
            hit = min((pair for pair in matches if pair[0] >= 0), default=None)
            if hit:
                index, tag = hit
                if self.closing:
                    self.closing = ""
                else:
                    if index:
                        yield text[:index]
                    self.closing = _TAGS[tag]
                    report_thinking()
                text = text[index + len(tag):]
                continue
            start = text.rfind("<")
            start = max(start, text.rfind("["))
            if start >= 0 and any(tag.startswith(text[start:]) for tag in markers):
                self.pending, text = text[start:], text[:start]
            if text and not self.closing:
                yield text
            return


def track_thinking(stream):
    """Coalesce consecutive signals and clear activity on text, error or cancellation."""
    @wraps(stream)
    async def tracked(*args, **kwargs):
        listener = _listener.get()
        active = False

        def transition(value):
            nonlocal active
            if value != active:
                active = value
                if listener:
                    listener(value)

        inline = _InlineFilter()
        iterator = stream(*args, **kwargs)
        try:
            while True:
                with observe_thinking(transition):
                    try:
                        text = await anext(iterator)
                    except StopAsyncIteration:
                        break
                pieces = inline.feed(text)
                while True:
                    with observe_thinking(transition):
                        piece = next(pieces, None)
                    if piece is None:
                        break
                    transition(False)
                    yield piece
            if inline.pending and not inline.closing:
                transition(False)
                yield inline.pending
        finally:
            transition(False)
            await iterator.aclose()
    return tracked
