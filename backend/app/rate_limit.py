"""Shared API rate limiter; defaults to process-local memory for development."""

import os

# limits loads its Redis client dynamically; import it explicitly so Vercel's
# dependency tracer includes the optional backend in the function bundle.
import redis  # noqa: F401

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=os.getenv("RATE_LIMIT_STORAGE_URI", "memory://"),
)
