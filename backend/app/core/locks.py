"""Shared re-entrant lock for coordinating concurrent SQLite task/chunk state transitions."""

import threading

# Re-entrant lock prevents race conditions when multiple worker threads poll/submit simultaneously.
cluster_lock = threading.RLock()
