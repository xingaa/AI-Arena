import asyncio
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from ..db.store import ArenaError


class Events:
    def __init__(self):
        self.listeners = defaultdict(set)
        self.versions = {}
        self.waiting = set()
        self.streams_ip = defaultdict(int)
        self.streams_room = defaultdict(int)

    def notify(self, room):
        for event in self.listeners.get(room, ()):
            event.set()

    def observe_version(self, room, version):
        if room in self.listeners and version > self.versions.get(room, -1):
            self.versions[room] = version
            self.notify(room)

    @asynccontextmanager
    async def subscribe(self, room):
        event = asyncio.Event()
        self.listeners[room].add(event)
        try:
            yield event
        finally:
            self.listeners[room].discard(event)
            if not self.listeners[room]:
                del self.listeners[room]
                self.versions.pop(room, None)


class RateLimiter:
    def __init__(self):
        self.entries = {}
        self.calls = 0

    def check(self, key, maximum, window=60):
        now = time.monotonic()
        self.calls += 1
        if self.calls % 100 == 0:
            self.entries = {k: v for k, v in self.entries.items() if v[1] > now}
        queue, expires = self.entries.get(key, (deque(), now + window))
        while queue and queue[0] <= now - window:
            queue.popleft()
        self.entries[key] = (queue, now + window)
        if len(queue) >= maximum:
            raise ArenaError('RATE_LIMITED', '请求过多，请按 Retry-After 重试。', 429, retryable=True)
        queue.append(now)
