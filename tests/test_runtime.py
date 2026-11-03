"""Real boundary tests: routing, containment, and integrity failures."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "tools" / "mm.py"


class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not TOOL.is_file():
            raise AssertionError("Missing implementation: tools/mm.py")
        spec = importlib.util.spec_from_file_location("mm", TOOL)
        cls.mm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mm)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for folder in ("registry", "agents", "system", "skills/math/references", "inputs"):
            (self.root / folder).mkdir(parents=True, exist_ok=True)
        files = {"skills/math/SKILL.md": "---\nname: math\ndescription: Solve equations.\n---\nUse exact arithmetic.\n",
                 "skills/math/references/example.md": "A required reference.",
                 "agents/solver.md": "Solve the supplied problem.",
                 "system/skill-protocol.md": "Load only selected skills.",
                 "inputs/题目.txt": "x + 1 = 2", "README.md": "Project entry."}
        for path, content in files.items():
            (self.root / path).write_bytes(content.encode("utf-8"))
        self.write_json("registry/skills.json", {"skills": [{"id": "math", "entry": "skills/math/SKILL.md", "source": "fixture", "python_modules": []}]})
        self.write_json("registry/agents.json", {"required_roles": ["solver"], "agents": [{"id": "solver", "file": "agents/solver.md", "skills": ["math"]}]})
        self.write_json("registry/file-lock.json", {"files": [{"path": p, "sha256": hashlib.sha256(c.encode()).hexdigest()} for p, c in files.items() if p.startswith("skills/")]})

    def tearDown(self):
        self.tmp.cleanup()

    def write_json(self, path, obj):
        (self.root / path).write_text(json.dumps(obj), encoding="utf-8")

    def test_packet_resolves_unicode_inputs_and_only_selected_skill(self):
        packet = self.mm.packet(self.root, "solver", ["math"], ["inputs/题目.txt"], "runs/r1/solver")
        self.assertEqual(packet["role"], "solver")
        self.assertEqual(packet["skills"], [{"id": "math", "path": str(self.root / "skills/math/SKILL.md")}])
        self.assertEqual(packet["inputs"], [str(self.root / "inputs/题目.txt")])
        self.assertEqual(packet["output"], str(self.root / "runs/r1/solver"))
        self.assertTrue((self.root / "runs/r1/solver").is_dir())
        self.assertTrue(packet["instructions"])

    def test_unassigned_skill_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "not assigned"):
            self.mm.packet(self.root, "solver", ["secret"], [], "runs/r1/solver")

    def test_reference_guides_reach_packet_and_missing_guide_blocks(self):
        registry = self.mm.read_json(self.root, 'registry/agents.json')
        registry['agents'][0]['reference_guides'] = ['system/skill-protocol.md']
        self.write_json('registry/agents.json', registry)
        packet = self.mm.packet(self.root, 'solver', ['math'], [], 'runs/good/solver')
        self.assertEqual(packet['reference_guides'], [str(self.root/'system/skill-protocol.md')])
        self.assertIn('reference_guides', packet['instructions'])
        registry['agents'][0]['reference_guides'] = ['missing.md']
        self.write_json('registry/agents.json', registry)
        with self.assertRaisesRegex(ValueError, 'missing reference guide'):
            self.mm.packet(self.root, 'solver', ['math'], [], 'runs/bad/solver')
        self.assertFalse((self.root/'runs/bad').exists())

    def test_output_cannot_escape_project(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            self.mm.packet(self.root, "solver", ["math"], [], "../escape")

    def test_invalid_packet_does_not_create_output(self):
        with self.assertRaises(ValueError):
            self.mm.packet(self.root, "solver", ["math"], ["inputs/missing.txt"], "runs/bad")
        self.assertFalse((self.root / "runs/bad").exists())

    def test_valid_package_and_readonly_validation(self):
        before = sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))
        self.assertEqual(self.mm.validate(self.root), [])
        self.assertEqual(before, sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*")))

    def test_corrupt_sidecar_is_detected(self):
        (self.root / "skills/math/references/example.md").write_text("changed", encoding="utf-8")
        self.assertTrue(any("hash" in e for e in self.mm.validate(self.root)))

    def test_missing_sidecar_is_detected(self):
        (self.root / "skills/math/references/example.md").unlink()
        self.assertTrue(any("missing" in e for e in self.mm.validate(self.root)))

    def test_unknown_role_skill_is_detected(self):
        self.write_json("registry/agents.json", {"required_roles": ["solver"], "agents": [{"id": "solver", "file": "agents/solver.md", "skills": ["unknown"]}]})
        self.assertTrue(any("unknown" in e for e in self.mm.validate(self.root)))

    def test_duplicate_skill_ids_are_detected(self):
        skill = {"id": "math", "entry": "skills/math/SKILL.md"}
        self.write_json("registry/skills.json", {"skills": [skill, skill]})
        self.assertTrue(any("duplicate" in e for e in self.mm.validate(self.root)))

    def test_registry_path_escape_is_detected(self):
        self.write_json("registry/skills.json", {"skills": [{"id": "math", "entry": "../outside.md"}]})
        self.assertTrue(any("outside" in e for e in self.mm.validate(self.root)))

    def test_missing_root_readme_is_detected(self):
        (self.root / "README.md").unlink()
        self.assertTrue(any("README" in e for e in self.mm.validate(self.root)))

    def test_missing_protocol_is_detected(self):
        (self.root / "system/skill-protocol.md").unlink()
        self.assertTrue(any("protocol" in e for e in self.mm.validate(self.root)))

    def test_cli_roundtrips_non_ascii_path_through_ascii_pipe(self):
        moved = self.root / "实验🧪"
        moved.mkdir()
        for p in list(self.root.iterdir()):
            if p != moved:
                p.rename(moved / p.name)
        env = dict(os.environ, PYTHONIOENCODING="ascii")
        result = subprocess.run([sys.executable, "-B", str(TOOL), "--root", str(moved),
                                 "packet", "solver", "--skills", "math", "--output", "runs/试验/solver"],
                                capture_output=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        parsed = json.loads(result.stdout.decode("ascii"))
        self.assertEqual(parsed["output"], str(moved / "runs/试验/solver"))

    def test_unlocked_reference_and_new_script_are_rejected(self):
        locked = json.loads((self.root / "registry/file-lock.json").read_text())
        locked["files"] = [e for e in locked["files"] if not e["path"].endswith("example.md")]
        self.write_json("registry/file-lock.json", locked)
        (self.root / "skills/math/references/example.md").write_bytes(b"corrupt")
        (self.root / "skills/math/new.py").write_bytes(b"print('unverified')")
        errors = self.mm.validate(self.root)
        self.assertTrue(any("unlocked" in e and "example.md" in e for e in errors))
        self.assertTrue(any("unlocked" in e and "new.py" in e for e in errors))

    def test_empty_registries_are_rejected(self):
        for file, field in (("agents", "agents"), ("skills", "skills"), ("file-lock", "files")):
            self.write_json(f"registry/{file}.json", {field: []})
        self.assertTrue(any("empty" in e for e in self.mm.validate(self.root)))

    def test_empty_agent_registry_is_rejected(self):
        self.write_json("registry/agents.json", {"agents": []})
        self.assertTrue(any("empty" in e for e in self.mm.validate(self.root)))

    def test_source_license_must_be_locked(self):
        (self.root / "references").mkdir()
        (self.root / "references/LICENSE.txt").write_bytes(b"MIT")
        self.write_json("references/source-lock.json", {"sources": [{"id": "fixture", "license_file": "references/LICENSE.txt"}]})
        self.assertTrue(any("license" in e and "unlocked" in e for e in self.mm.validate(self.root)))

    def test_upstream_script_prefix_is_resolved_to_local_skill(self):
        path = self.mm.resource(self.root, "math", "skills/math/references/example.md")
        self.assertEqual(path, self.root / "skills/math/references/example.md")

    def test_resource_cannot_cross_skill_boundary(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            self.mm.resource(self.root, "math", "../../agents/solver.md")

    def test_missing_required_role_is_rejected(self):
        self.write_json("registry/agents.json", {"required_roles": ["solver", "auditor"], "agents": [{"id": "solver", "file": "agents/solver.md", "skills": ["math"]}]})
        self.assertTrue(any("required role" in e for e in self.mm.validate(self.root)))

    def test_role_skill_binding_must_be_list_not_string(self):
        self.write_json("registry/agents.json", {"required_roles": ["solver"], "agents": [{"id": "solver", "file": "agents/solver.md", "skills": "math"}]})
        self.assertTrue(any("schema" in e for e in self.mm.validate(self.root)))


if __name__ == "__main__":
    unittest.main()
