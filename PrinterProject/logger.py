import logging
import sys


def _build_logger() -> logging.Logger:
    fmt = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
    )
    log = logging.getLogger('lpd')
    log.setLevel(logging.DEBUG)

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    log.addHandler(ch)

    fh = logging.FileHandler('lpd_server.log')
    fh.setFormatter(fmt)
    log.addHandler(fh)

    return log


logger = _build_logger()
