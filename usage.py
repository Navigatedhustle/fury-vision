"""Anonymous aggregate usage from returned local vLLM requests only."""

import threading
from collections import deque


class Meter:
    def __init__(self):
        self.lock = threading.Lock()
        self.counts = dict(
            requests=0, unknown=0, prompt=0, completion=0, reviews=0, queries=0
        )
        self.recent = deque(maxlen=16)

    def record(self, usage, scope, elapsed):
        a, b = [(usage or {}).get(k) for k in ("prompt_tokens", "completion_tokens")]
        with self.lock:
            if any(type(v) != int or v < 0 for v in (a, b)):
                self.counts["unknown"] += 1
                return None
            item = dict(
                prompt=a,
                completion=b,
                total=a + b,
                scope=scope,
                seconds=round(elapsed, 3),
            )
            self.counts["requests"] += 1
            self.counts["prompt"] += a
            self.counts["completion"] += b
            self.counts[scope] += 1
            self.recent.append(item)
            return item

    def snapshot(self):
        with self.lock:
            return dict(
                self.counts,
                total=self.counts["prompt"] + self.counts["completion"],
                recent=list(self.recent),
            )


meter = Meter()
