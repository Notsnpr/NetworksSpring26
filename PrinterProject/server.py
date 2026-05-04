#!/usr/bin/env python3
"""
LPD print server — RFC 1179
Listens on port 515 and dispatches jobs to /dev/usb/lp0.

Usage:
    sudo python3 server.py
    # or without root via authbind:
    authbind --deep python3 server.py
"""

import signal
import socket
import sys
import threading

from job_queue import JobQueue
from logger import logger
from lpd_handler import LPDHandler
from printer import Printer

HOST = '0.0.0.0'
PORT = 515
BACKLOG = 10

_stop = threading.Event()


def _print_worker(q: JobQueue, printer: Printer) -> None:
    logger.info('Print worker ready.')
    while not _stop.is_set():
        job = q.get(timeout=1.0)
        if job is None:
            continue
        logger.info(
            f'[{job.job_id}] Printing: user={job.user} '
            f'ip={job.sender_ip} size={job.size}B'
        )
        ok = printer.print_job(job.job_id, job.data)
        logger.info(f'[{job.job_id}] {"OK" if ok else "FAILED"}')
        q.done()
    logger.info('Print worker stopped.')


def _client_thread(conn: socket.socket, addr, q: JobQueue) -> None:
    LPDHandler(conn, addr, q).handle()


def main() -> None:
    q = JobQueue()
    printer = Printer()

    worker = threading.Thread(
        target=_print_worker,
        args=(q, printer),
        daemon=True,
        name='print-worker',
    )
    worker.start()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        srv.bind((HOST, PORT))
    except PermissionError:
        logger.error(
            f'Permission denied binding to port {PORT}. '
            'Run as root or use: sudo setcap cap_net_bind_service=+ep $(which python3)'
        )
        sys.exit(1)
    except OSError as exc:
        logger.error(f'Cannot bind {HOST}:{PORT}: {exc}')
        sys.exit(1)

    srv.listen(BACKLOG)
    srv.settimeout(1.0)
    logger.info(f'LPD server listening on {HOST}:{PORT}')

    def _shutdown(sig: int, _frame) -> None:
        logger.info(f'Received signal {sig}, shutting down.')
        _stop.set()
        srv.close()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    while not _stop.is_set():
        try:
            conn, addr = srv.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        t = threading.Thread(
            target=_client_thread,
            args=(conn, addr, q),
            daemon=True,
        )
        t.start()

    _stop.set()
    worker.join(timeout=5.0)
    logger.info('Server exited cleanly.')


if __name__ == '__main__':
    main()
