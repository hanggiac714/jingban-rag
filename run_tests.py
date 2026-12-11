"""Run local regression tests with temporary files and caches under D:\\RAG2."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()

import unittest

if __name__=='__main__':
    suite = unittest.defaultTestLoader.discover(str(ROOT),pattern='test_*.py')
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
