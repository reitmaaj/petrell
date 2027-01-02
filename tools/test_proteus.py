"""Run from the checkout root. An empty or skipped suite cannot pass."""
import unittest

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.discover("tests/proteus")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.testsRun or result.skipped or not result.wasSuccessful():
        raise SystemExit("Required Proteus tests missing, skipped or failed")
