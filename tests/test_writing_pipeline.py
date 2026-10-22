"""Observable mandatory-outline and skill-loading contracts."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "tools/mm.py"


class WritingPipelineTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("mm_writing", TOOL)
        self.mm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mm)
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for name in ("registry", "agents", "system", "runs/case/inputs"):
            (self.root / name).mkdir(parents=True)
        (self.root / "README.md").write_text("entry")
        (self.root / "agents/writer.md").write_text("writer")
        (self.root / "agents/abstract_editor.md").write_text("abstract editor")
        (self.root / "system/skill-protocol.md").write_text("protocol")
        self.write("registry/skills.json", {"skills": [{"id": "scientific-writing", "entry": "README.md"}, {"id": "shuorenhua", "entry": "README.md"}]})
        self.write("registry/file-lock.json", {"files": [{"path": "README.md", "sha256": __import__('hashlib').sha256(b"entry").hexdigest()}]})
        self.write("registry/agents.json", {"required_roles": ["writer", "abstract_editor"], "agents": [
            {"id": "writer", "file": "agents/writer.md", "skills": ["scientific-writing", "shuorenhua"], "default_skills": ["scientific-writing"], "required_skills": ["shuorenhua"], "requires_outline": True},
            {"id": "abstract_editor", "file": "agents/abstract_editor.md", "skills": ["scientific-writing", "shuorenhua"], "default_skills": ["scientific-writing"], "required_skills": ["shuorenhua"], "requires_outline": True, "requires_verified_claims": True}]})

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, data):
        (self.root / path).write_text(json.dumps(data), encoding="utf-8")

    def outline(self, status="ready", sections=None):
        self.write("runs/case/inputs/outline.json", {"document_type": "paper-outline", "status": status, "sections": sections if sections is not None else [{"title": "模型与求解", "purpose": "说明模型如何回答题意", "requirement_ids": ["Q1"]}]})
        return "runs/case/inputs/outline.json"

    def test_writer_without_outline_is_rejected_before_output_creation(self):
        with self.assertRaisesRegex(ValueError, "outline"):
            self.mm.packet(self.root, "writer", ["scientific-writing"], [], "runs/case/writer")
        self.assertFalse((self.root / "runs/case/writer").exists())

    def test_mandatory_humanizing_skill_is_added_to_explicit_selection(self):
        path = self.outline()
        packet = self.mm.packet(self.root, "writer", ["scientific-writing"], [path], "runs/case/writer")
        self.assertIn("shuorenhua", [s["id"] for s in packet["skills"]])
        self.assertEqual(packet["outline"], str(self.root / path))

    def test_stale_and_empty_outlines_are_rejected(self):
        for status, sections in (("stale", [{"title": "模型", "purpose": "回答", "requirement_ids": ["Q1"]}]), ("ready", [])):
            with self.subTest(status=status, sections=sections):
                path = self.outline(status, sections)
                with self.assertRaisesRegex(ValueError, "outline"):
                    self.mm.packet(self.root, "writer", None, [path], "runs/case/writer")

    def test_outline_missing_section_purpose_is_rejected(self):
        path = self.outline(sections=[{"title": "模型", "requirement_ids": ["Q1"]}])
        with self.assertRaisesRegex(ValueError, "outline"):
            self.mm.packet(self.root, "writer", None, [path], "runs/case/writer")

    def test_abstract_editor_requires_verified_claims_and_result_index(self):
        outline = self.outline()
        with self.assertRaisesRegex(ValueError, "claim ledger"):
            self.mm.packet(self.root, "abstract_editor", None, [outline], "runs/case/abstract")
        self.write("runs/case/inputs/claims.json", {"claims": [{"claim_id": "C1", "critical": True, "status": "pending"}]})
        self.write("runs/case/inputs/results.json", {"results": [{"claim_id": "C1", "status": "passed"}]})
        inputs = [outline, "runs/case/inputs/claims.json", "runs/case/inputs/results.json"]
        with self.assertRaisesRegex(ValueError, "verified claim"):
            self.mm.packet(self.root, "abstract_editor", None, inputs, "runs/case/abstract")
        self.write("runs/case/inputs/claims.json", {"claims": [{"claim_id": "C1", "critical": True, "status": "passed"}]})
        packet = self.mm.packet(self.root, "abstract_editor", None, inputs, "runs/case/abstract")
        self.assertIn("shuorenhua", [s["id"] for s in packet["skills"]])


if __name__ == "__main__":
    unittest.main()
