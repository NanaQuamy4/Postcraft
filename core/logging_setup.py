# ============================================================
#  DESIGN AGENT — Logging Setup
# ============================================================

import logging
import os

from config import LOG_PATH


def setup_logging():
    """Configure console and file logging."""
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)

    root_logger = logging.getLogger()
    if root_logger.handlers:
        return

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_PATH, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
