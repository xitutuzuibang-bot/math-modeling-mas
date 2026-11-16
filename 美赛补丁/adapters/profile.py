"""Load the seasonal profile and check its rules and frozen source files."""

import hashlib
import json
import math
from pathlib import Path
import re
import stat


PROFILE_ID = "shuwei-2026-autumn"
# Update these pins only after reviewing the seasonal rules, provenance and original bytes.
REVIEWED_PROFILE_SHA256 = "718efd6ec5ca997bde301fc9d350684af38d1860322083b3749ad9c7abdc69bc"
REVIEWED_SOURCE_INDEX_SHA256 = "503944f01f4bf581aa2f9343474dfb8a80901379f87ef1eb04a99109da614c65"
PROFILE_FIELDS = {
    "profile_id", "schema_version", "competition", "season", "year",
    "language", "sources", "rules", "unresolved",
}
SOURCE_IDS = {"R", "F", "C", "AI", "T"}
RULE_FIELDS = {"id", "kind", "value", "source_id", "locator", "status"}
RULE_IDS_BY_TYPE = {
    int: {
        "problems_per_team", "summary_physical_page", "toc_physical_page",
        "body_start_physical_page", "counted_page_limit", "printed_page_number_start",
        "body_font_size_pt", "attachment_size_mb", "suspected_aigc_threshold_percent",
        "total_similarity_threshold_percent",
    },
    str: {
        "paper_language", "printed_page_denominator_scope", "body_font_name",
        "max_paper_size", "table_caption_position", "figure_caption_position",
        "citation_requirements", "reproducible_source_programs", "submission_source_programs",
        "paper_filename_pattern", "commitment_filename_pattern", "support_filename_pattern",
        "competition_starts_at", "competition_ends_at", "submission_deadline_at",
        "backup_email_submission", "ai_rules_effective_from", "ai_disclosure_and_verification",
        "result_notice_period", "commercial_display_scope",
    },
    bool: {
        "references_count_toward_limit", "appendix_excluded_from_limit", "appendix_new_page",
        "ai_report_excluded_from_limit", "ai_report_new_page", "body_header_team_and_page_number",
        "charts_in_english", "anonymous_paper", "prefer_journals_and_books",
        "single_paper_pdf", "team_signature_required", "independent_team_work",
        "formal_team_core_work_required",
    },
    list: {
        "eligible_problem_ids", "summary_page_contents", "commitment_extensions",
        "support_extensions", "ai_report_contents",
    },
}
RULE_VALUE_TYPES = {
    rule_id: value_type
    for value_type, rule_ids in RULE_IDS_BY_TYPE.items()
    for rule_id in rule_ids
}
FROZEN_PENDING = {
    "printed_page_denominator_scope", "submission_source_programs", "backup_email_submission",
    "result_notice_period", "commercial_display_scope",
}
INTERPRETATIONS = FROZEN_PENDING | {
    "references_count_toward_limit", "appendix_new_page", "ai_report_new_page",
    "printed_page_number_start",
}
RECOMMENDATIONS = {"prefer_journals_and_books", "attachment_size_mb"}


def _reject_nonfinite(value: str) -> None:
    raise ValueError(f"Nonfinite JSON number: {value}")


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        _reject_nonfinite(value)
    return number


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _read_json(path: Path) -> object:
    return json.loads(
        path.read_text(encoding="utf-8-sig"),
        parse_constant=_reject_nonfinite,
        parse_float=_finite_float,
        object_pairs_hook=_unique_object,
    )


def _canonical_sha256(document: object) -> str:
    canonical = json.dumps(
        document, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _supported_profile(profile: object) -> bool:
    return (
        isinstance(profile, dict)
        and profile.get("profile_id") == PROFILE_ID
        and type(profile.get("schema_version")) is int
        and profile["schema_version"] == 1
    )


def load_profile(path: Path) -> dict:
    """Read the supported profile from disk."""
    profile = _read_json(path)
    if not _supported_profile(profile):
        raise ValueError(f"Expected profile_id={PROFILE_ID} and schema_version=1")
    return profile


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _text_list(value: object) -> bool:
    return isinstance(value, list) and bool(value) and all(_text(item) for item in value)


def _local_mode(path: Path) -> int:
    # Inspect metadata without opening a Windows directory handle for realpath.
    info = path.lstat()
    attributes = getattr(info, "st_file_attributes", 0)
    if stat.S_ISLNK(info.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"{path.name} must not be a link or reparse point")
    return info.st_mode


def _check_sources(source_root: Path, errors: list[str]) -> str | None:
    try:
        if not stat.S_ISDIR(_local_mode(source_root)):
            raise ValueError("source_root must be a directory")
        index_path = source_root / "index.json"
        if not stat.S_ISREG(_local_mode(index_path)):
            raise ValueError("index.json must be a regular file")
        index = _read_json(index_path)
        index_sha256 = _canonical_sha256(index)
    except (OSError, ValueError, RecursionError) as exc:
        errors.append(f"Cannot read source index: {exc}")
        return None

    reviewed_index = index_sha256 == REVIEWED_SOURCE_INDEX_SHA256
    if not reviewed_index:
        errors.append("Canonical SHA-256 does not match the reviewed source index")

    if (
        not isinstance(index, dict)
        or type(index.get("schema_version")) is not int
        or index["schema_version"] != 2
        or not isinstance(index.get("sources"), dict)
    ):
        errors.append("Expected source index schema_version=2 and sources object")
        return index_sha256

    sources = index["sources"]
    if set(sources) != SOURCE_IDS:
        errors.append("Source index must contain R, F, C, AI, and T")

    seen_filenames = set()
    for source_id in sorted(SOURCE_IDS & sources.keys()):
        entry = sources[source_id]
        if not isinstance(entry, dict):
            errors.append(f"{source_id}: expected source entry object")
            continue
        if (
            not _text(entry.get("original_filename"))
            or not _text(entry.get("scope"))
            or not (_text(entry.get("url")) or entry.get("acquisition") == "participant_copy")
        ):
            errors.append(f"{source_id}: missing source filename, scope, or provenance")
        filename = entry.get("filename")
        if not isinstance(filename, str) or not re.fullmatch(r"[\w-]+\.(pdf|zip)", filename, re.ASCII):
            errors.append(f"{source_id}: filename must name a local PDF or ZIP in the source root")
            continue
        if filename.casefold() in seen_filenames:
            errors.append(f"{source_id}: repeated source filename {filename}")
            continue
        seen_filenames.add(filename.casefold())
        digest = entry.get("sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            errors.append(f"{source_id}: expected lowercase SHA-256 in index")
            continue
        if not reviewed_index:
            continue
        try:
            source_path = source_root / filename
            if not stat.S_ISREG(_local_mode(source_path)):
                raise ValueError("filename must name a regular file in the source root")
            with source_path.open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != digest:
                    errors.append(f"{source_id}: SHA-256 mismatch for {filename}")
        except FileNotFoundError:
            errors.append(f"{source_id}: missing {filename}. See requirements/sources/SOURCE-SETUP.md")
        except (OSError, ValueError) as exc:
            errors.append(f"{source_id}: cannot read {filename}: {exc}")
    return index_sha256


def _check_rules(profile: dict, errors: list[str]) -> list[str]:
    rules = profile.get("rules")
    if not isinstance(rules, list):
        errors.append("rules must be a list")
        return []

    seen = set()
    pending = []
    for rule in rules:
        if not isinstance(rule, dict) or not _text(rule.get("id")):
            errors.append("Expected rule object with a nonempty id")
            continue
        rule_id = rule["id"]
        value_type = RULE_VALUE_TYPES.get(rule_id)
        if value_type is None:
            errors.append(f"{rule_id}: unknown rule id")
            continue
        if rule_id in seen:
            errors.append(f"{rule_id}: duplicate rule id")
            continue
        seen.add(rule_id)
        if set(rule) != RULE_FIELDS:
            errors.append(f"{rule_id}: missing or unexpected rule fields")
        expected_kind = "required"
        if rule_id in INTERPRETATIONS:
            expected_kind = "interpretation"
        if rule_id in RECOMMENDATIONS:
            expected_kind = "recommended"
        if rule.get("kind") != expected_kind:
            errors.append(f"{rule_id}: expected kind={expected_kind}")
        source_id = rule.get("source_id")
        if not isinstance(source_id, str) or source_id not in SOURCE_IDS or not _text(rule.get("locator")):
            errors.append(f"{rule_id}: expected registered source_id and locator")
        value = rule.get("value")
        if type(value) is not value_type:
            errors.append(f"{rule_id}: expected value of type {value_type.__name__}")
        elif (value_type is list and not _text_list(value)) or (value_type is str and not _text(value)):
            errors.append(f"{rule_id}: expected nonempty text")
        elif value_type is int and value <= 0:
            errors.append(f"{rule_id}: expected a positive integer")
        status = rule.get("status")
        if status == "pending":
            pending.append(rule_id)
        elif status != "confirmed" or rule_id in FROZEN_PENDING:
            errors.append(f"{rule_id}: invalid status for the frozen source set")

    for rule_id in sorted(RULE_VALUE_TYPES.keys() - seen):
        errors.append(f"{rule_id}: missing required rule entry")

    unresolved = profile.get("unresolved")
    if (
        not isinstance(unresolved, dict)
        or set(unresolved) != set(pending)
        or not all(_text(reason) for reason in unresolved.values())
    ):
        errors.append("unresolved must give one nonempty explanation for each pending rule")
    return pending


def check_profile(profile: dict, source_root: Path) -> dict:
    """Validate the reviewed configuration and return its source index digest."""
    errors: list[str] = []
    pending: list[str] = []
    if not _supported_profile(profile):
        errors.append(f"Expected profile_id={PROFILE_ID} and schema_version=1")
    else:
        if set(profile) != PROFILE_FIELDS:
            errors.append("Missing or unexpected profile fields")
        if (
            profile.get("competition") != "Shu Wei Cup"
            or profile.get("season") != "autumn"
            or type(profile.get("year")) is not int
            or profile["year"] != 2026
            or profile.get("language") != "en"
        ):
            errors.append("Expected the 2026 autumn Shu Wei Cup profile in English")
        source_ids = profile.get("sources")
        if not _text_list(source_ids) or len(source_ids) != len(SOURCE_IDS) or set(source_ids) != SOURCE_IDS:
            errors.append("sources must list R, F, C, AI, and T once each")
        pending = _check_rules(profile, errors)
        try:
            if _canonical_sha256(profile) != REVIEWED_PROFILE_SHA256:
                errors.append("Canonical SHA-256 does not match the reviewed profile")
        except (TypeError, ValueError, RecursionError) as exc:
            errors.append(f"Cannot compute reviewed profile SHA-256: {exc}")
    source_index_sha256 = _check_sources(source_root, errors)
    return {
        "passed": not errors,
        "errors": errors,
        "pending_rules": pending,
        "source_index_sha256": source_index_sha256,
    }
