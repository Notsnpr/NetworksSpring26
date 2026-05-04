"""
RFC 1179 LPD protocol handler.

Command bytes (client → daemon):
  0x01  Print any waiting jobs
  0x02  Receive a print job        ← we handle this
  0x03  Send queue state (short)
  0x04  Send queue state (long)
  0x05  Remove jobs

Sub-command bytes within a receive-job session:
  0x01  Abort job
  0x02  Receive control file
  0x03  Receive data file

Wire format for sub-commands:
  <sub_byte><count> SP <name> LF
  → server ACKs 0x00
  → client sends <count> raw bytes
  → client sends 0x00 (trailing null)
  → server ACKs 0x00
"""

import socket
from typing import Optional, Tuple

from job_queue import JobQueue, PrintJob
from logger import logger

_CMD_PRINT_WAIT  = 0x01
_CMD_RECV_JOB    = 0x02
_CMD_QUEUE_SHORT = 0x03
_CMD_QUEUE_LONG  = 0x04
_CMD_REMOVE      = 0x05

_SUB_ABORT   = 0x01
_SUB_CONTROL = 0x02
_SUB_DATA    = 0x03

_MAX_LINE = 1024


def _parse_control(raw: bytes) -> dict:
    meta: dict = {}
    for line in raw.decode('utf-8', errors='replace').splitlines():
        if len(line) < 2:
            continue
        code, value = line[0], line[1:]
        if code == 'H':
            meta['hostname'] = value
        elif code == 'P':
            meta['user'] = value
        elif code == 'J':
            meta['job_name'] = value
        elif code == 'N':
            meta['filename'] = value
    return meta


class LPDHandler:
    def __init__(self, conn: socket.socket, addr: Tuple[str, int], q: JobQueue) -> None:
        self.conn = conn
        self.addr = addr
        self.ip = addr[0]
        self.q = q

    # ------------------------------------------------------------------ I/O

    def _readline(self) -> Optional[bytes]:
        """Read bytes until LF; strip trailing CR; return None on error/EOF."""
        buf = b''
        while True:
            try:
                b = self.conn.recv(1)
            except OSError:
                return None
            if not b:
                return None
            if b == b'\n':
                return buf.rstrip(b'\r')
            buf += b
            if len(buf) > _MAX_LINE:
                logger.warning(f'[{self.ip}] Oversized command line, closing.')
                return None

    def _readn(self, n: int) -> Optional[bytes]:
        """Read exactly n bytes; return None if connection drops."""
        buf = bytearray()
        while len(buf) < n:
            try:
                chunk = self.conn.recv(n - len(buf))
            except OSError:
                return None
            if not chunk:
                return None
            buf.extend(chunk)
        return bytes(buf)

    def _ack(self, code: int = 0) -> None:
        try:
            self.conn.sendall(bytes([code]))
        except OSError:
            pass

    # ------------------------------------------------------------------ file rx

    def _recv_file(self, count: int) -> Optional[bytes]:
        """Receive count bytes then the mandatory trailing null byte."""
        data = self._readn(count)
        if data is None:
            return None
        null = self._readn(1)
        if null != b'\x00':
            logger.warning(f'[{self.ip}] Expected trailing null, got {null!r}')
        return data

    # ------------------------------------------------------------------ commands

    def _do_recv_job(self, queue_name: str) -> None:
        job_id = JobQueue.next_id()
        job = PrintJob(job_id=job_id, sender_ip=self.ip, queue_name=queue_name)
        logger.info(f'[{job_id}] Incoming job from {self.ip}, queue="{queue_name}"')
        self._ack(0)

        while True:
            hdr = self._readline()
            if hdr is None:
                logger.debug(f'[{job_id}] Client closed connection.')
                break
            if not hdr:
                continue

            sub = hdr[0]
            rest = hdr[1:].decode('utf-8', errors='replace').strip()

            if sub == _SUB_ABORT:
                logger.info(f'[{job_id}] Abort sub-command received.')
                self._ack(0)
                return

            elif sub == _SUB_CONTROL:
                parts = rest.split(None, 1)
                if len(parts) < 2:
                    logger.error(f'[{job_id}] Malformed control header: {rest!r}')
                    self._ack(1)
                    return
                try:
                    count = int(parts[0])
                except ValueError:
                    logger.error(f'[{job_id}] Non-integer byte count: {parts[0]!r}')
                    self._ack(1)
                    return
                self._ack(0)
                raw = self._recv_file(count)
                if raw is None:
                    logger.error(f'[{job_id}] Control file transfer failed.')
                    return
                job.control_data = raw
                meta = _parse_control(raw)
                job.job_name = meta.get('job_name', 'unknown')
                job.user     = meta.get('user',     'unknown')
                job.hostname = meta.get('hostname', 'unknown')
                logger.info(
                    f'[{job_id}] Control file OK — '
                    f'user={job.user} host={job.hostname} name={job.job_name}'
                )
                self._ack(0)

            elif sub == _SUB_DATA:
                parts = rest.split(None, 1)
                if len(parts) < 2:
                    logger.error(f'[{job_id}] Malformed data header: {rest!r}')
                    self._ack(1)
                    return
                try:
                    count = int(parts[0])
                except ValueError:
                    logger.error(f'[{job_id}] Non-integer byte count: {parts[0]!r}')
                    self._ack(1)
                    return
                self._ack(0)
                raw = self._recv_file(count)
                if raw is None:
                    logger.error(f'[{job_id}] Data file transfer failed.')
                    return
                job.data += raw
                logger.info(f'[{job_id}] Data chunk: {len(raw)} bytes (total {job.size})')
                self._ack(0)

            else:
                logger.warning(f'[{job_id}] Unknown sub-command 0x{sub:02x}')
                self._ack(1)
                return

        if job.data:
            self.q.put(job)
            logger.info(
                f'[{job_id}] Enqueued — '
                f'user={job.user} ip={job.sender_ip} '
                f'size={job.size}B queue_depth={self.q.depth()}'
            )
        else:
            logger.warning(f'[{job_id}] No data received; job discarded.')

    # ------------------------------------------------------------------ entry

    def handle(self) -> None:
        logger.info(f'Connection: {self.ip}:{self.addr[1]}')
        try:
            line = self._readline()
            if not line:
                logger.warning(f'[{self.ip}] Empty command, closing.')
                return

            cmd = line[0]
            arg = line[1:].decode('utf-8', errors='replace').strip()

            if cmd == _CMD_RECV_JOB:
                self._do_recv_job(arg)
            elif cmd == _CMD_PRINT_WAIT:
                logger.info(f'[{self.ip}] Print-waiting for "{arg}" (jobs auto-processed).')
                self._ack(0)
            elif cmd in (_CMD_QUEUE_SHORT, _CMD_QUEUE_LONG):
                logger.info(f'[{self.ip}] Queue status request — not implemented.')
                self._ack(0)
                self.conn.sendall(b'\n')
            elif cmd == _CMD_REMOVE:
                logger.info(f'[{self.ip}] Remove-jobs request — not implemented.')
                self._ack(0)
            else:
                logger.warning(f'[{self.ip}] Unknown command 0x{cmd:02x}')
                self._ack(1)

        except Exception as exc:
            logger.exception(f'[{self.ip}] Unhandled error: {exc}')
        finally:
            try:
                self.conn.close()
            except OSError:
                pass
            logger.info(f'[{self.ip}] Connection closed.')
