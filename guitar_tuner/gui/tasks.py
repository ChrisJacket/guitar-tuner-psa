"""
guitar_tuner/gui/tasks.py
=========================
Run blocking work off the Tk thread and deliver the outcome back on it.
"""
import threading
import tkinter as tk
from concurrent.futures import Future
from typing import Any, Callable, Optional


class BackgroundTask:
    """
    Executes ``func`` on a daemon thread. ``on_success(result)`` or ``on_error(exception)`` is
    then called on the Tk thread (Tk widgets must never be touched from the worker).
    """

    def __init__(
        self,
        widget: tk.Misc,
        func: Callable[[], Any],
        on_success: Callable[[Any], None],
        on_error: Callable[[BaseException], None],
        poll_ms: int = 50,
    ):
        self._widget = widget
        self._func = func
        self._on_success = on_success
        self._on_error = on_error
        self._poll_ms = poll_ms
        self._future: Future = Future()
        self._cancelled = False
        self._delivered = False
        self._after_id: Optional[str] = None

    def start(self) -> "BackgroundTask":
        threading.Thread(target=self._work, daemon=True).start()
        self._schedule_poll()
        return self

    @property
    def running(self) -> bool:
        """True until the outcome has been delivered (or the task was cancelled)."""
        return not self._cancelled and not self._delivered

    def cancel(self) -> None:
        """Drop the outcome; the worker thread itself cannot be interrupted."""
        self._cancelled = True
        if self._after_id is not None:
            try:
                self._widget.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None

    def _work(self) -> None:
        try:
            self._future.set_result(self._func())
        except BaseException as e:
            self._future.set_exception(e)

    def _schedule_poll(self) -> None:
        try:
            self._after_id = self._widget.after(self._poll_ms, self._poll)
        except tk.TclError:
            self._cancelled = True  # widget destroyed

    def _poll(self) -> None:
        self._after_id = None
        if self._cancelled:
            return
        if not self._future.done():
            self._schedule_poll()
            return
        self._delivered = True
        error = self._future.exception()
        if error is None:
            self._on_success(self._future.result())
        else:
            self._on_error(error)
