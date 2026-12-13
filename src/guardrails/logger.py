"""Logger that redacts PII-shaped tokens before a line is emitted."""

import logging

from src.guardrails.redact import redact

_FILTER_ATTR = "_pii_redacting_filter"


class _RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        if record.args:
            record.args = tuple(
                redact(arg) if isinstance(arg, str) else arg for arg in record.args
            )
        return True


def get_logger(name: str) -> logging.Logger:
    """Return a logger that strips PII from messages and %-style arguments."""
    logger = logging.getLogger(name)
    if not getattr(logger, _FILTER_ATTR, False):
        logger.addFilter(_RedactingFilter())
        setattr(logger, _FILTER_ATTR, True)
        if logger.level == logging.NOTSET:
            logger.setLevel(logging.INFO)
    return logger
