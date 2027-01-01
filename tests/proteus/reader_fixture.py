"""One real bootstrap per test process. Each test language links its own modules."""
from functools import lru_cache

from petrell.loader import Reader


@lru_cache(maxsize=1)
def reader_service():
    return Reader()
