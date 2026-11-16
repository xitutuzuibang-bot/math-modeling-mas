import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

PATCH = Path(__file__).resolve().parents[1]
PROFILE = PATCH / "profiles" / "shuwei-2026-autumn.json"
SOURCES = PATCH / "requirements" / "sources"
sys.path.insert(0, str(PATCH))


class ProfileTests(unittest.TestCase):
    def setUp(self):
        index = json.loads((SOURCES / "index.json").read_text(encoding="utf-8"))
        if not all((SOURCES / entry["filename"]).is_file() for entry in index["sources"].values()):
            self.skipTest("import the frozen rule originals to run these integration tests")
        try:
            from adapters.profile import check_profile, load_profile
        except ModuleNotFoundError as exc:
            if exc.name not in {"adapters", "adapters.profile"}:
                raise
            self.fail("The adapters.profile module has not been implemented")
        self.check_profile = check_profile
        self.load_profile = load_profile
        self.profile = load_profile(PROFILE)
        self.rules = {rule["id"]: rule for rule in self.profile["rules"]}

    def test_frozen_profile_checks_successfully(self):
        result = self.check_profile(self.profile, SOURCES)
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["errors"], [])

    def test_autumn_layout_uses_english_and_physical_page_boundaries(self):
        self.assertEqual(self.profile["language"], "en")
        expected = {
            "counted_page_limit": 25,
            "summary_physical_page": 1,
            "toc_physical_page": 2,
            "body_start_physical_page": 3,
        }
        for rule_id, value in expected.items():
            with self.subTest(rule=rule_id):
                self.assertEqual(self.rules[rule_id]["value"], value)

    def test_unregistered_source_is_an_error(self):
        self.rules["counted_page_limit"]["source_id"] = "unknown-source"
        result = self.check_profile(self.profile, SOURCES)
        self.assertFalse(result["passed"])
        self.assertTrue(any("counted_page_limit" in error for error in result["errors"]))

    def test_source_hash_rejects_one_changed_byte(self):
        with tempfile.TemporaryDirectory(prefix="profile-test-") as temp:
            copied = Path(temp) / "sources"
            shutil.copytree(SOURCES, copied)
            index = json.loads((copied / "index.json").read_text(encoding="utf-8"))
            pdf = copied / index["sources"]["F"]["filename"]
            with pdf.open("r+b") as stream:
                first = stream.read(1)
                stream.seek(0)
                stream.write(bytes([first[0] ^ 1]))
            result = self.check_profile(self.profile, copied)
        self.assertFalse(result["passed"])
        self.assertTrue(any("SHA-256" in error for error in result["errors"]))

    def test_source_filename_cannot_escape_frozen_root(self):
        with tempfile.TemporaryDirectory(prefix="profile-test-") as temp:
            copied = Path(temp) / "sources"
            shutil.copytree(SOURCES, copied)
            index_path = copied / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            filename = index["sources"]["F"]["filename"]
            shutil.copyfile(copied / filename, Path(temp) / filename)
            index["sources"]["F"]["filename"] = f"../{filename}"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            result = self.check_profile(self.profile, copied)
        self.assertFalse(result["passed"])
        self.assertTrue(any("filename" in error for error in result["errors"]))

    def test_programs_conflict_survives_structure_check_as_pending(self):
        result = self.check_profile(self.profile, SOURCES)
        self.assertTrue(result["passed"], result)
        self.assertIn("submission_source_programs", result["pending_rules"])
        self.assertIn("submission_source_programs", self.profile["unresolved"])
        self.rules["submission_source_programs"]["status"] = "confirmed"
        self.assertFalse(self.check_profile(self.profile, SOURCES)["passed"])

    def test_attachment_20_mb_is_recommendation(self):
        rule = self.rules["attachment_size_mb"]
        self.assertEqual(rule["value"], 20)
        self.assertEqual(rule["kind"], "recommended")
        rule["kind"] = "required"
        self.assertFalse(self.check_profile(self.profile, SOURCES)["passed"])

    def test_loader_rejects_unsupported_identity_or_schema(self):
        for field, value in (
            ("profile_id", "another-profile"),
            ("schema_version", 2),
            ("schema_version", True),
            ("schema_version", 1.0),
        ):
            with self.subTest(field=field, value=value), tempfile.TemporaryDirectory() as temp:
                profile_path = Path(temp) / "profile.json"
                profile = {**self.profile, field: value}
                profile_path.write_text(json.dumps(profile), encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.load_profile(profile_path)

    def test_invalid_numeric_values_and_unknown_rule_fail_validation(self):
        for value in (True, float("nan"), float("inf"), "25"):
            with self.subTest(value=value):
                self.rules["counted_page_limit"]["value"] = value
                result = self.check_profile(self.profile, SOURCES)
                self.assertFalse(result["passed"])
                self.assertTrue(any("counted_page_limit" in error for error in result["errors"]))
        self.rules["counted_page_limit"]["value"] = 25
        extra = {**self.rules["counted_page_limit"], "id": "unregistered_rule"}
        self.profile["rules"].append(extra)
        result = self.check_profile(self.profile, SOURCES)
        self.assertFalse(result["passed"])
        self.assertTrue(any("unregistered_rule" in error for error in result["errors"]))

    def test_missing_and_duplicate_rule_ids_are_rejected(self):
        self.profile["rules"].remove(self.rules["counted_page_limit"])
        self.profile["rules"].append(copy.deepcopy(self.rules["toc_physical_page"]))
        result = self.check_profile(self.profile, SOURCES)
        self.assertFalse(result["passed"])
        self.assertTrue(any("counted_page_limit" in error for error in result["errors"]))
        self.assertTrue(any("toc_physical_page" in error for error in result["errors"]))

    def test_reviewed_rule_values_sources_and_locators_cannot_change(self):
        changes = {
            "counted_page_limit": {"value": 100},
            "paper_language": {"value": "zh"},
            "summary_physical_page": {"value": 9},
            "ai_report_excluded_from_limit": {"value": False},
            "appendix_excluded_from_limit": {"value": False},
            "references_count_toward_limit": {"value": False},
            "ai_report_new_page": {"value": False},
            "attachment_size_mb": {"value": 200},
            "ai_rules_effective_from": {"value": "2027-01-01"},
            "body_start_physical_page": {"source_id": "T", "locator": "Unrelated template example"},
        }
        for rule_id, fields in changes.items():
            with self.subTest(rule_id=rule_id):
                profile = copy.deepcopy(self.profile)
                rule = next(rule for rule in profile["rules"] if rule["id"] == rule_id)
                rule.update(fields)
                result = self.check_profile(profile, SOURCES)
                self.assertFalse(result["passed"])
                self.assertTrue(any("reviewed profile" in error for error in result["errors"]))

    def test_replacing_source_and_editing_its_index_still_fails(self):
        with tempfile.TemporaryDirectory(prefix="profile-test-") as temp:
            copied = Path(temp) / "sources"
            shutil.copytree(SOURCES, copied)
            index_path = copied / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            entry = index["sources"]["F"]
            pdf = copied / entry["filename"]
            modified = pdf.read_bytes() + b"changed source"
            pdf.write_bytes(modified)
            entry["sha256"] = hashlib.sha256(modified).hexdigest()
            entry["user_path"] = "invented origin"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            result = self.check_profile(self.profile, copied)
        self.assertFalse(result["passed"])
        self.assertTrue(any("reviewed source index" in error for error in result["errors"]))

    def test_reformatting_json_preserves_canonical_source_digest(self):
        baseline = self.check_profile(self.profile, SOURCES)
        self.assertRegex(baseline["source_index_sha256"], r"^[0-9a-f]{64}$")
        with tempfile.TemporaryDirectory(prefix="profile-test-") as temp:
            copied = Path(temp) / "sources"
            shutil.copytree(SOURCES, copied)
            index_path = copied / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            index_path.write_text(json.dumps(index, ensure_ascii=True, sort_keys=True), encoding="utf-8")
            profile_path = Path(temp) / "profile.json"
            profile_path.write_text(json.dumps(self.profile, sort_keys=True), encoding="utf-8")
            result = self.check_profile(self.load_profile(profile_path), copied)
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["source_index_sha256"], baseline["source_index_sha256"])

    def test_rejects_nonfinite_values_and_duplicate_keys_in_profile_json(self):
        canonical = PROFILE.read_text(encoding="utf-8")
        for invalid_version in ("NaN", "Infinity", "-Infinity", "1e999"):
            invalid = canonical.replace('"value": 25', f'"value": {invalid_version}', 1)
            with self.subTest(fragment=invalid_version), tempfile.TemporaryDirectory() as temp:
                profile_path = Path(temp) / "profile.json"
                profile_path.write_text(invalid, encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.load_profile(profile_path)
        duplicate = canonical.replace('"language": "en"', '"language": "zh", "language": "en"')
        with tempfile.TemporaryDirectory() as temp:
            profile_path = Path(temp) / "profile.json"
            profile_path.write_text(duplicate, encoding="utf-8")
            with self.assertRaises(ValueError):
                self.load_profile(profile_path)


if __name__ == "__main__":
    unittest.main()
