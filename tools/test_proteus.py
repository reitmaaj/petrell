"""Run from the checkout root. An empty or skipped suite cannot pass."""
import os
from tempfile import TemporaryDirectory
import unittest

if __name__ == "__main__":
    # Keep one-off test grammars out of the user's default cache.
    with TemporaryDirectory() as cache_home:
        os.environ["XDG_CACHE_HOME"] = cache_home
        suite = unittest.defaultTestLoader.discover("tests/proteus")
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.testsRun or result.skipped or not result.wasSuccessful():
        raise SystemExit("Required Proteus tests missing, skipped or failed")
