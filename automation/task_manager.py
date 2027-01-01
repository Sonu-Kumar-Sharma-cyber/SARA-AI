"""Controlled multitasking scheduler with exclusive desktop-input lock."""
from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable


class TaskManager:
    """Runs independent background tasks in parallel while serializing desktop-input control."""

    def __init__(self, max_workers: int = 3) -> None:
        self._pool = ThreadPoolExecutor(max_workers=max(1, max_workers), thread_name_prefix="sara-worker")
        self._desktop_lock = threading.Lock()
        self._active_desktop_tasks = 0
        self.peak_desktop_concurrency = 0
        self._meta_lock = threading.Lock()

    def submit(self, fn: Callable[[], Any], requires_desktop: bool = False) -> Future[Any]:
        def _wrapped() -> Any:
            if not requires_desktop:
                return fn()
            with self._desktop_lock:
                with self._meta_lock:
                    self._active_desktop_tasks += 1
                    self.peak_desktop_concurrency = max(self.peak_desktop_concurrency, self._active_desktop_tasks)
                try:
                    return fn()
                finally:
                    with self._meta_lock:
                        self._active_desktop_tasks -= 1

        return self._pool.submit(_wrapped)

    def shutdown(self, wait: bool = True) -> None:
        self._pool.shutdown(wait=wait, cancel_futures=True)
