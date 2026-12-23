"""Readiness of the knowledge endpoints: the last source verification and when to repeat it.

The API verifies its source once at startup (medgraph.reconcile.verify). The
knowledge endpoints (/entities, /search, /reason, /agent) serve only while that
verification is ``ready``; otherwise they answer 503 and /ready says why.

- A ready result is kept for the life of the process. A change made to the
  source after that is not detected until the API restarts; a reload therefore
  ends with an API restart (docs/engineering/SNOWFLAKE_RELOAD_PLAN.md).
- A result that is not ready is retried at most once every RETRY_S seconds,
  on the next request, so a source that comes back is picked up without a
  restart and a source that stays down is not hammered.
- Verification never repairs anything: it only reads.
"""

from __future__ import annotations

import threading
import time
from typing import Callable

from medgraph import reconcile
from medgraph.reconcile import Verification

RETRY_S = 30.0


class NotReady(Exception):
    """The knowledge endpoints are closed: the source is not verified as the expected dataset."""

    def __init__(self, verification: Verification) -> None:
        super().__init__(verification.status)
        self.verification = verification


class Readiness:
    def __init__(self, verify: Callable[[], Verification] | None = None,
                 clock: Callable[[], float] = time.monotonic, retry_s: float = RETRY_S) -> None:
        self._verify = verify or (lambda: reconcile.verify())
        self._clock = clock
        self._retry_s = retry_s
        self._lock = threading.Lock()
        self._result: Verification | None = None
        self._last: float | None = None

    def check(self, *, force: bool = False) -> Verification:
        """The current verification, re-running it when it is missing, forced or a stale failure."""
        with self._lock:
            result = self._result
            due = (
                force
                or result is None
                or (not result.ready and self._clock() - (self._last or 0.0) >= self._retry_s)
            )
            if due:
                self._result = self._verify()
                self._last = self._clock()
            return self._result

    def graph(self):
        """(asserted, inferred, proofs) of the verified source. Raises NotReady."""
        result = self.check()
        if not result.ready:
            raise NotReady(result)
        return result.graph

    def dataset(self):
        """The verified typed rows ({table: rows}) behind graph(). Raises NotReady."""
        result = self.check()
        if not result.ready or result.dataset is None:
            raise NotReady(result)
        return result.dataset

    def reset(self) -> None:
        with self._lock:
            self._result = None
            self._last = None


STATE = Readiness()
