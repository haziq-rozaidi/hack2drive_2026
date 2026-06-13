"""
Real-Time Scheduling Framework.

Do not modify this file. RTTask and TaskPriority define the concurrency
and scheduling model for the entire project.
"""

import ctypes
import threading
import time

from core import shared_state


class TaskPriority:
    HIGH = 1
    MEDIUM = 2
    LOW = 3


class RTTask(threading.Thread):
    """
    Real-Time Task implementing:
    - Concurrency (inherits threading.Thread)
    - Task Period (enforced in run loop)
    - Task Priority (set via Win32 SetThreadPriority API)
    """

    def __init__(self, name: str, period: float, priority: int, execute_func):
        super().__init__()
        self.name = name
        self.period = period
        self.priority = priority
        self.execute_func = execute_func
        self.daemon = True

    def run(self) -> None:
        print(f"[{self.name}] Started | Period: {self.period}s | Priority: {self.priority}")
        try:
            handle = ctypes.windll.kernel32.GetCurrentThread()
            if self.priority == TaskPriority.HIGH:
                ctypes.windll.kernel32.SetThreadPriority(handle, 2)
            elif self.priority == TaskPriority.MEDIUM:
                ctypes.windll.kernel32.SetThreadPriority(handle, 0)
            elif self.priority == TaskPriority.LOW:
                ctypes.windll.kernel32.SetThreadPriority(handle, -2)
        except Exception:
            pass

        while not shared_state.stop_event.is_set():
            start_time = time.time()
            self.execute_func()
            exec_time = time.time() - start_time
            sleep_time = self.period - exec_time
            if exec_time > self.period:
                print(
                    f"[{self.name}] WARNING: Deadline missed — "
                    f"exec {exec_time * 1000:.2f}ms > period {self.period * 1000:.2f}ms"
                )
            time.sleep(max(0.0, sleep_time))
