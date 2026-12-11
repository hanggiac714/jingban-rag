"""Curated offline checks; not the full historical regression suite."""
import sys,unittest
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from runtime_paths import configure_runtime
configure_runtime()
suite=unittest.defaultTestLoader.loadTestsFromNames(('test_residence_overview', 'test_residence_flow', 'test_residence_procedure_topics', 'test_residence_scope', 'test_residence_proxy', 'test_balanced_repairs', 'test_render_dialogue', 'test_dialogue', 'test_material_display', 'test_request_recovery', 'test_persistence', 'test_runtime_identity', 'test_standalone_entry', 'test_public_inventory', 'test_settings', 'test_connections'))
result=unittest.TextTestRunner(verbosity=1).run(suite)
raise SystemExit(0 if result.wasSuccessful() else 1)
