"""Read-only guard tests for boss-query skill pack.
Python stdlib only. Run with: python -m pytest tests/test_boss_query_readonly.py -q
"""
import sys
import unittest
from pathlib import Path

# Ensure repo root on path for scripts import
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import importlib.util

# Load sync_skills_to_bot as a module since scripts/ is not a package
_scripts_path = Path(__file__).resolve().parents[1] / "scripts" / "sync_skills_to_bot.py"
_spec = importlib.util.spec_from_file_location("sync_skills_to_bot", _scripts_path)
_sync_mod = importlib.util.module_from_spec(_spec)
_sys_modules = sys.modules.copy()
try:
    sys.modules["sync_skills_to_bot"] = _sync_mod
    _spec.loader.exec_module(_sync_mod)
finally:
    sys.modules.clear()
    sys.modules.update(_sys_modules)

load_yaml = _sync_mod.load_yaml
validate_manifest = _sync_mod.validate_manifest
sync_skills = _sync_mod.sync_skills


class TestValidateManifest(unittest.TestCase):
    def _valid_manifest(self):
        return {
            "pack": {
                "read_only": True,
                "default_policy": "allowlist",
            },
            "runtime_guards": {
                "allow_mutations": False,
                "allow_secrets": False,
                "allow_deploy": False,
                "allow_command_execution": False,
            },
        }

    def test_valid_passes(self):
        errors = validate_manifest(self._valid_manifest())
        self.assertEqual(errors, [])

    def test_missing_read_only(self):
        m = self._valid_manifest()
        m["pack"]["read_only"] = False
        errors = validate_manifest(m)
        self.assertIn("manifest.pack.read_only must be true", errors)

    def test_wrong_policy(self):
        m = self._valid_manifest()
        m["pack"]["default_policy"] = "denylist"
        errors = validate_manifest(m)
        self.assertIn("manifest.pack.default_policy must be 'allowlist'", errors)

    def test_mutations_allowed(self):
        m = self._valid_manifest()
        m["runtime_guards"]["allow_mutations"] = True
        errors = validate_manifest(m)
        self.assertIn("runtime_guards.allow_mutations must be false", errors)

    def test_secrets_allowed(self):
        m = self._valid_manifest()
        m["runtime_guards"]["allow_secrets"] = True
        errors = validate_manifest(m)
        self.assertIn("runtime_guards.allow_secrets must be false", errors)

    def test_deploy_allowed(self):
        m = self._valid_manifest()
        m["runtime_guards"]["allow_deploy"] = True
        errors = validate_manifest(m)
        self.assertIn("runtime_guards.allow_deploy must be false", errors)

    def test_command_execution_allowed(self):
        m = self._valid_manifest()
        m["runtime_guards"]["allow_command_execution"] = True
        errors = validate_manifest(m)
        self.assertIn("runtime_guards.allow_command_execution must be false", errors)


class TestLoadYaml(unittest.TestCase):
    def test_loads_existing_manifest(self):
        repo = Path(__file__).resolve().parents[1]
        manifest_path = repo / "skills" / "boss-query" / "manifest.yaml"
        self.assertTrue(manifest_path.exists(), "manifest.yaml must exist")
        data = load_yaml(manifest_path)
        self.assertIn("pack", data)
        self.assertEqual(data["pack"]["read_only"], True)

    def test_minimal_yaml_fallback(self):
        _minimal_yaml_load = _sync_mod._minimal_yaml_load
        text = "key1: val1\nkey2: val2\n"
        result = _minimal_yaml_load(text)
        self.assertEqual(result.get("key1"), "val1")
        self.assertEqual(result.get("key2"), "val2")


class TestSyncSkillsDryRun(unittest.TestCase):
    def test_dry_run_returns_zero(self):
        repo = Path(__file__).resolve().parents[1]
        bot_env = repo / "tmp_bot_env_test"
        rc = sync_skills(repo, bot_env, dry_run=True)
        self.assertEqual(rc, 0)

    def test_dry_run_does_not_create(self):
        repo = Path(__file__).resolve().parents[1]
        bot_env = repo / "tmp_bot_env_test"
        sync_skills(repo, bot_env, dry_run=True)
        self.assertFalse((bot_env / "skills" / "boss-query").exists())


class TestOutputConstraints(unittest.TestCase):
    def test_manifest_has_output_constraints(self):
        repo = Path(__file__).resolve().parents[1]
        manifest_path = repo / "skills" / "boss-query" / "manifest.yaml"
        data = load_yaml(manifest_path)
        oc = data.get("output_constraints", {})
        self.assertEqual(oc.get("max_response_chars"), 500)
        self.assertEqual(oc.get("max_sentences"), 3)
        self.assertEqual(oc.get("format_preference"), "table-first")


class TestBotConfigTemplate(unittest.TestCase):
    def test_template_has_read_only(self):
        repo = Path(__file__).resolve().parents[1]
        template_path = repo / "config" / "boss-bot-template.yaml"
        self.assertTrue(template_path.exists(), "boss-bot-template.yaml must exist")
        data = load_yaml(template_path)
        self.assertEqual(data.get("bot", {}).get("read_only"), True)
        self.assertEqual(data.get("runtime_guards", {}).get("read_only"), True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
