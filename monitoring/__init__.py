"""Restricted structured log fields. Never serialize requests, exceptions or broker payloads."""

import json
import logging
from datetime import UTC, datetime

logger = logging.getLogger("quantflow")
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.setLevel(logging.INFO)
logger.propagate = False


def audit(event, *, status=None, duration_ms=None):
    logger.info(
        json.dumps(
            dict(
                at=datetime.now(UTC).isoformat(),
                event=event,
                status=status,
                duration_ms=duration_ms,
            )
        )
    )
