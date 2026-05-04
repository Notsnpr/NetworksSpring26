import os

from logger import logger

DEVICE = '/dev/usb/lp0'
CHUNK_SIZE = 4096


class Printer:
    def __init__(self, device: str = DEVICE) -> None:
        self.device = device

    def is_available(self) -> bool:
        return os.path.exists(self.device)

    def print_job(self, job_id: str, data: bytes) -> bool:
        if not data:
            logger.warning(f'[{job_id}] No data to print.')
            return False

        if not self.is_available():
            logger.error(f'[{job_id}] Printer device not found: {self.device}')
            return False

        try:
            with open(self.device, 'wb') as dev:
                sent = 0
                while sent < len(data):
                    end = min(sent + CHUNK_SIZE, len(data))
                    dev.write(data[sent:end])
                    dev.flush()
                    sent = end
            logger.info(f'[{job_id}] Wrote {sent} bytes to {self.device}.')
            return True
        except PermissionError:
            logger.error(
                f'[{job_id}] Permission denied on {self.device}. '
                'Add user to the "lp" group or run as root.'
            )
        except OSError as exc:
            logger.error(f'[{job_id}] OS error writing to printer: {exc}')
        return False
