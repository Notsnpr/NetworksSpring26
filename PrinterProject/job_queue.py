import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class PrintJob:
    job_id: str
    sender_ip: str
    queue_name: str
    control_data: bytes = b''
    data: bytes = b''
    job_name: str = 'unknown'
    user: str = 'unknown'
    hostname: str = 'unknown'
    received_at: float = field(default_factory=time.time)

    @property
    def size(self) -> int:
        return len(self.data)


class JobQueue:
    _lock = threading.Lock()
    _counter = 0

    def __init__(self) -> None:
        self._q: queue.Queue[PrintJob] = queue.Queue()

    @classmethod
    def next_id(cls) -> str:
        with cls._lock:
            cls._counter += 1
            return f'job_{cls._counter:06d}'

    def put(self, job: PrintJob) -> None:
        self._q.put(job)

    def get(self, timeout: float = 1.0) -> Optional[PrintJob]:
        try:
            return self._q.get(timeout=timeout)
        except queue.Empty:
            return None

    def done(self) -> None:
        self._q.task_done()

    def depth(self) -> int:
        return self._q.qsize()
