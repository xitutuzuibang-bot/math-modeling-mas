"""Local skill integrity and dispatch CLI. Never executes upstream code."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
from urllib.parse import unquote, urlsplit
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
FORMAL_CONTEXT_FIELDS = {"research": "research_plan", "writing": "writing_manifest", "audit": "audit_ready"}
if __package__:
    from .reference_policy import effective_policy, exemplar_guide
else:
    _policy_spec = importlib.util.spec_from_file_location('_mm_reference_policy', Path(__file__).with_name('reference_policy.py'))
    _policy_module = importlib.util.module_from_spec(_policy_spec)
    _policy_spec.loader.exec_module(_policy_module)
    effective_policy, exemplar_guide = _policy_module.effective_policy, _policy_module.exemplar_guide


def contained(root, value):
    root = Path(root).resolve()
    path = (root / value).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"path outside project: {value}")
    return path


def read_json(root, value):
    return json.loads(contained(root, value).read_text(encoding="utf-8-sig"))


def records(data, key):
    if not isinstance(data, dict) or not isinstance(data.get(key), list):
        raise ValueError(f"schema: {key} must be a list")
    value = data[key]
    if not value:
        raise ValueError(f"empty registry: {key}")
    if not all(isinstance(row, dict) for row in value):
        raise ValueError(f"schema: {key} rows must be objects")
    return value


def string_list(value, field):
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ValueError(f"schema: {field} must be a list of nonempty strings")
    return value


def catalog(root):
    skills = records(read_json(root, "registry/skills.json"), "skills")
    agent_data = read_json(root, "registry/agents.json")
    agents = records(agent_data, "agents")
    for label, rows in (("skill", skills), ("agent", agents)):
        ids = []
        for row in rows:
            for field in ("id", "entry" if label == "skill" else "file"):
                if not isinstance(row.get(field), str) or not row[field].strip():
                    raise ValueError(f"schema: {label}.{field} must be a nonempty string")
            ids.append(row["id"])
            if label == "agent":
                string_list(row.get("skills"), f"{row['id']}.skills")
                string_list(row.get("default_skills", []), f"{row['id']}.default_skills")
                string_list(row.get("required_skills", []), f"{row['id']}.required_skills")
                string_list(row.get("reference_guides", []), f"{row['id']}.reference_guides")
                if not isinstance(row.get("requires_outline", False), bool):
                    raise ValueError("schema: requires_outline must be boolean")
                if not isinstance(row.get("requires_verified_claims", False), bool):
                    raise ValueError("schema: requires_verified_claims must be boolean")
                if not isinstance(row.get("requires_research_review", False), bool):
                    raise ValueError("schema: requires_research_review must be boolean")
                if row.get("formal_context") is not None and row["formal_context"] not in FORMAL_CONTEXT_FIELDS:
                    raise ValueError("schema: invalid formal_context")
        if len(ids) != len(set(ids)):
            raise ValueError(f"duplicate {label} ids")
    required = string_list(agent_data.get("required_roles"), "required_roles")
    if not required:
        raise ValueError("empty required_roles")
    for name in required:
        if name not in {a["id"] for a in agents}:
            raise ValueError(f"missing required role: {name}")
    return {s["id"]: s for s in skills}, {a["id"]: a for a in agents}


def validate(root):
    errors = []
    try:
        if not (Path(root) / "README.md").is_file():
            errors.append("missing root README.md")
        if not contained(root, "system/skill-protocol.md").is_file():
            errors.append("missing shared skill protocol")
        skills, agents = catalog(root)
        for skill in skills.values():
            path = contained(root, skill["entry"])
            if not path.is_file():
                errors.append(f"missing skill entry: {skill['entry']}")
        for agent in agents.values():
            for guide in agent.get("reference_guides", []):
                if not contained(root, guide).is_file():
                    errors.append(f"missing reference guide: {agent['id']}/{guide}")
            if not contained(root, agent["file"]).is_file():
                errors.append(f"missing agent file: {agent['file']}")
            for name in agent["skills"]:
                if name not in skills:
                    errors.append(f"unknown skill {name} assigned to {agent['id']}")
            for name in agent.get("default_skills", []):
                if name not in agent["skills"]:
                    errors.append(f"default skill not assigned: {agent['id']}/{name}")
            for name in agent.get("required_skills", []):
                if name not in agent["skills"]:
                    errors.append(f"required skill not assigned: {agent['id']}/{name}")
        locked = records(read_json(root, "registry/file-lock.json"), "files")
        for item in locked:
            if not isinstance(item.get("path"), str) or not isinstance(item.get("sha256"), str):
                raise ValueError("schema: locked files need string path and sha256")
        paths = [item["path"] for item in locked]
        if len(paths) != len(set(paths)):
            errors.append("duplicate locked file paths")
        for item in locked:
            path = contained(root, item["path"])
            if not path.is_file():
                errors.append(f"missing locked file: {item['path']}")
            elif hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
                errors.append(f"hash mismatch: {item['path']}")
        for skill in skills.values():
            if skill["entry"] not in paths:
                errors.append(f"unlocked skill entry: {skill['entry']}")
        locked_paths = set(paths)
        for path in (Path(root) / "skills").rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix not in (".pyc", ".pyo"):
                relative = path.relative_to(root).as_posix()
                contained(root, relative)
                if relative not in locked_paths:
                    errors.append(f"unlocked skill resource: {relative}")
        source_file = Path(root) / "references/source-lock.json"
        if source_file.is_file():
            for source in records(read_json(root, "references/source-lock.json"), "sources"):
                license_path = source["license_file"]
                if not contained(root, license_path).is_file():
                    errors.append(f"missing source license: {license_path}")
                if license_path not in locked_paths:
                    errors.append(f"unlocked source license: {license_path}")
        # Validate distributed sources, not generated runtime/vendor caches.
        readmes = []
        for directory, dirs, names in os.walk(root):
            if Path(directory) == Path(root):
                dirs[:] = [name for name in dirs if name not in ('runs', '.git')]
            readmes.extend(Path(directory) / name for name in names if name.lower().startswith('readme'))
        for path in readmes:
            if path != Path(root) / "README.md":
                errors.append(f"extra README: {path.relative_to(root)}")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        errors.append(str(exc))
    return errors


def resource(root, skill_id, upstream_path):
    root = Path(root).resolve()
    skills, _ = catalog(root)
    if skill_id not in skills:
        raise ValueError(f"unknown skill: {skill_id}")
    skill = skills[skill_id]
    base = contained(root, skill["entry"]).parent
    value = upstream_path.replace("\\", "/")
    prefix = f"skills/{skill_id}/"
    value = value[len(prefix):] if value.startswith(prefix) else value
    candidate = (base / value).resolve()
    if not candidate.is_relative_to(base):
        raise ValueError("resource outside selected skill directory")
    locked = records(read_json(root, "registry/file-lock.json"), "files")
    for item in locked:
        if item.get("original_path") == upstream_path.replace("\\", "/") and item.get("source") == skill.get("source"):
            candidate = contained(root, item["path"])
            break
    if not candidate.is_relative_to(base):
        raise ValueError("resource outside selected skill directory")
    matches = [f for f in locked if contained(root, f["path"]) == candidate]
    if not candidate.is_file() or not matches:
        raise ValueError(f"missing or unlocked resource: {upstream_path}")
    if hashlib.sha256(candidate.read_bytes()).hexdigest() != matches[0]["sha256"]:
        raise ValueError("resource hash mismatch")
    return candidate


def ml_module():
    spec = importlib.util.spec_from_file_location('mm_ml_data', Path(__file__).with_name('ml_data.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def resolve_local_skill(skill_id, local_skill_roots):
    """Resolve a separately installed skill and verify its local lock."""
    config = (local_skill_roots or {}).get(skill_id)
    if not isinstance(config, dict) or not config.get('root') or not config.get('lock'):
        raise ValueError(f'dependency_missing: {skill_id} requires local root and lock')
    base = Path(config['root']).resolve()
    lock = Path(config['lock']).resolve()
    try:
        data = json.loads(lock.read_text(encoding='utf-8-sig'))
        if data.get('schema_version') != 1:
            raise ValueError('unsupported snapshot lock version')
        files = data['files']
        required = {'SKILL.md', 'references/default-requirements.md', 'references/audit-checklist.md',
                    'references/model-and-reproducibility.md', 'references/writing-review.md',
                    'references/report-contract.md', 'references/inventory-tool.md',
                    'references/official-rules-2026.md', 'references/distillation-notes.md',
                    'references/source-manifest.json', 'scripts/manuscript_inventory.py'}
        if not isinstance(files, dict) or not required.issubset(files):
            raise ValueError('incomplete lock')
        for name, digest in files.items():
            path = (base / name).resolve()
            if not path.is_relative_to(base) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError(f'missing or changed resource: {name}')
        # Follow relative Markdown links and explicitly mentioned skill resource paths.
        queue = ['SKILL.md']; visited = set()
        while queue:
            name = queue.pop()
            if name in visited:
                continue
            visited.add(name)
            path = (base / name).resolve()
            if not path.is_relative_to(base) or name not in files or not path.is_file():
                raise ValueError(f'unlocked referenced resource: {name}')
            if path.suffix.lower() != '.md':
                continue
            content = path.read_text(encoding='utf-8-sig')
            links = re.findall(r'!?\[[^\]]*\]\(([^)]+)\)', content)
            codepaths = re.findall(r'`((?:references|scripts)/[^`\s]+)`', content)
            for link, origin in [(x, path.parent) for x in links] + [(x, base) for x in codepaths]:
                parsed = urlsplit(link.strip().split(' ', 1)[0])
                if parsed.scheme or parsed.netloc or not parsed.path:
                    continue
                target = (origin / unquote(parsed.path)).resolve()
                if not target.is_relative_to(base):
                    raise ValueError(f'referenced resource outside snapshot: {link}')
                relative = target.relative_to(base).as_posix()
                if relative not in files or not target.is_file():
                    raise ValueError(f'unlocked referenced resource: {relative}')
                queue.append(relative)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(f'dependency_missing: {skill_id}: {exc}') from exc
    return base / 'SKILL.md'


def _checked_task_context(run_root, kind, context_ref, outline):
    if __package__:
        from .research_protocol import check_protocol
        from .run_control import check_audit_ready, check_writing
        from .quality_gates import sha256
    else:
        tools_dir = str(Path(__file__).resolve().parent)
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        from research_protocol import check_protocol
        from run_control import check_audit_ready, check_writing
        from quality_gates import sha256

    context_field = FORMAL_CONTEXT_FIELDS[kind]
    review = None
    if kind == "writing" and outline is not None:
        review = read_json(run_root, outline).get("research_review")
        if not isinstance(review, dict) or not review.get("writing_manifest"):
            raise ValueError("writing requires outline.research_review.writing_manifest")
        if contained(run_root, review.get("run_root", ".")) != run_root:
            raise ValueError("writing review must belong to the same run")
        if context_ref is not None and contained(run_root, context_ref) != contained(run_root, review["writing_manifest"]):
            raise ValueError("writing_manifest differs from outline research review")
        context_ref = review["writing_manifest"]
    if not context_ref:
        raise ValueError(f"formal {kind} task requires {context_field}")

    context_path = contained(run_root, context_ref)
    digest = sha256(context_path)
    context = read_json(run_root, context_path)
    ledger = None
    if kind == "audit":
        result = check_audit_ready(run_root, context)
        paths = [Path(path) for path in result["inputs"]]
    else:
        fields = ["claims", "research_protocol"]
        if kind == "writing":
            fields += ["results", "research_execution", "reasoning_depth", "research_handoff"]
            if review is not None:
                for review_key, manifest_key in (("dossier", "reasoning_depth"), ("ledger", "claims"),
                                                 ("handoff", "research_handoff")):
                    if review_key in review and contained(run_root, review[review_key]) != contained(run_root, context[manifest_key]):
                        raise ValueError(f"writing_manifest {manifest_key} differs from outline research review")
        studies = string_list(context.get("comparison_studies"), "comparison_studies")
        if len(studies) != len(set(studies)):
            raise ValueError("comparison_studies must have distinct paths")
        paths = [contained(run_root, context[key]) for key in fields] + [contained(run_root, path) for path in studies]
        ledger = read_json(run_root, context["claims"])
        result = (check_writing(run_root, context) if kind == "writing" else
                  check_protocol(run_root, read_json(run_root, context["research_protocol"]), ledger,
                                 [read_json(run_root, path) for path in studies]))
    if not result["passed"]:
        raise ValueError(f"{context_field} failed: " + "; ".join(result["errors"][:5]))
    if sha256(context_path) != digest:
        raise ValueError(f"{context_field} changed during validation")
    return {"kind": context_field, "path": context_path.relative_to(run_root).as_posix(), "sha256": digest}, [context_path, *paths], ledger


def packet(root, role, selected, inputs, output, pipeline=None, run_root=None, reference_policy=None,
           local_skill_roots=None, task_phase="formal", research_plan=None, writing_manifest=None, audit_ready=None):
    root = Path(root).resolve()
    external_run = Path(run_root).resolve() if run_root is not None else None
    if external_run is not None:
        if not external_run.is_dir():
            raise ValueError("run root must be an existing directory")
        if external_run.is_relative_to(root) or root.is_relative_to(external_run):
            raise ValueError("explicit run root must be separate from the package")
        if pipeline is not None:
            raise ValueError("external run root is not supported by pipelines")
    data_root = external_run or root
    out = contained(data_root, output)
    if external_run is not None:
        if out == external_run:
            raise ValueError("output must be a task directory under the explicit run root")
        state_root = external_run
    else:
        runs = root / 'runs'
        if not out.is_relative_to(runs) or out == runs:
            raise ValueError("output must be a task directory under runs/")
        state_root = runs / out.relative_to(runs).parts[0]
    policy = effective_policy(reference_policy, state_root)
    skills, agents = catalog(root)
    if role not in agents:
        raise ValueError(f"unknown role: {role}")
    agent = agents[role]
    if task_phase not in ("formal", "exploratory"):
        raise ValueError("unknown task_phase")
    if task_phase == "exploratory" and ((state_root / 'drafts') not in out.parents):
        raise ValueError("exploratory output must be a task directory under the run's drafts/")
    kind = agent.get("formal_context") if task_phase == "formal" and pipeline is None else None
    context_refs = {"research": research_plan, "writing": writing_manifest, "audit": audit_ready}
    if any(value is not None and name != kind for name, value in context_refs.items()):
        raise ValueError("formal context option does not apply to this role and phase")
    if kind and not agent.get("requires_outline") and not context_refs[kind]:
        raise ValueError(f"formal task requires {FORMAL_CONTEXT_FIELDS[kind]}")
    selected = list(dict.fromkeys(selected if selected is not None else agent.get("default_skills", [])))
    pipeline_context = None
    if pipeline is not None:
        if pipeline != 'ml-data':
            raise ValueError('unknown pipeline')
        pipeline_context, pipeline_skills = ml_module().prepare(root, role, inputs)
        selected = list(dict.fromkeys(selected + pipeline_skills))
    selected = list(dict.fromkeys(selected + agent.get("required_skills", [])))
    for name in selected:
        if name not in agent["skills"]:
            raise ValueError(f"skill not assigned to {role}: {name}")
    problems = validate(root)
    if problems:
        raise ValueError("invalid package: " + "; ".join(problems[:5]))
    skill_paths = {}
    skill_lock_digests = {}
    for name in selected:
        if skills[name].get("availability") == "external_local_skill":
            # Resolve once with missing-config handling, then bracket a second validation
            # with lock reads so the returned digest describes the validated snapshot.
            skill_paths[name] = resolve_local_skill(name, local_skill_roots)
            lock_path = Path(local_skill_roots[name]['lock'])
            before = hashlib.sha256(lock_path.read_bytes()).hexdigest()
            resolve_local_skill(name, local_skill_roots)
            after = hashlib.sha256(lock_path.read_bytes()).hexdigest()
            if before != after:
                raise ValueError(f'dependency_missing: {name}: lock changed during resolution')
            skill_lock_digests[name] = after
        else:
            skill_paths[name] = contained(root, skills[name]["entry"])
    resolved_inputs = [contained(data_root, name) for name in inputs]
    for path in resolved_inputs:
        if not path.exists():
            raise ValueError(f"missing input: {path}")
    outline = None
    research_ledger = None
    if task_phase == "formal" and agent.get("requires_outline"):
        for path in resolved_inputs:
            if path.is_file() and path.suffix.lower() == ".json":
                try:
                    candidate = json.loads(path.read_text(encoding="utf-8-sig"))
                except (ValueError, OSError):
                    continue
                if not isinstance(candidate, dict) or candidate.get("document_type") != "paper-outline":
                    continue
                sections = candidate.get("sections")
                if candidate.get("status") != "ready" or not isinstance(sections, list) or not sections:
                    raise ValueError("outline must be ready and contain sections")
                for section in sections:
                    if not isinstance(section, dict) or not all(isinstance(section.get(k), str) and section[k].strip() for k in ("title", "purpose")):
                        raise ValueError("outline sections need title and purpose")
                    try:
                        string_list(section.get("requirement_ids"), "outline requirement_ids")
                    except ValueError as exc:
                        raise ValueError(f"outline invalid: {exc}") from exc
                outline = path
                break
        if outline is None:
            raise ValueError("writing requires an input paper-outline JSON before drafting")
    task_context = None
    if kind:
        task_context, context_paths, research_ledger = _checked_task_context(
            state_root, kind, context_refs[kind], outline)
        resolved_inputs = list(dict.fromkeys(resolved_inputs + context_paths))
    elif task_phase == "formal" and agent.get("requires_research_review"):
        if outline is None:
            raise ValueError("research review requires an outline")
        outline_data = json.loads(outline.read_text(encoding="utf-8-sig"))
        review = outline_data.get("research_review")
        if not isinstance(review, dict) or not all(review.get(k) for k in ("run_root", "dossier", "ledger")):
            raise ValueError("writing requires outline.research_review with run_root, dossier and ledger")
        review_root = contained(data_root, review["run_root"])
        if external_run is not None:
            if review_root != external_run:
                raise ValueError("research review run_root must match explicit run root")
        elif not review_root.is_relative_to(root / "runs") or review_root == root / "runs":
            raise ValueError("research review run_root must be under runs/")
        if not outline.is_relative_to(review_root) or not contained(data_root, output).is_relative_to(review_root):
            raise ValueError("outline, research review and output must belong to the same run")
        dossier_path = contained(review_root, review["dossier"])
        ledger_path = contained(review_root, review["ledger"])
        dossier = json.loads(dossier_path.read_text(encoding="utf-8-sig"))
        ledger = json.loads(ledger_path.read_text(encoding="utf-8-sig"))
        research_ledger = ledger
        if str(Path(__file__).resolve().parent) not in sys.path:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
        from reasoning_depth import check_reasoning_depth
        result = check_reasoning_depth(review_root, dossier, ledger)
        if not result["passed"]:
            raise ValueError("research review failed: " + "; ".join(result["errors"][:5]))
        resolved_inputs = list(dict.fromkeys(resolved_inputs + [dossier_path, ledger_path]))
        if agent.get('requires_research_handoff'):
            from research_handoff import check
            handoff_path = contained(review_root, review.get('handoff', 'evidence/research-handoff.json'))
            handoff = json.loads(handoff_path.read_text(encoding='utf-8-sig'))
            result = check(review_root, handoff, ledger)
            if not result['passed']:
                raise ValueError('research handoff failed: ' + '; '.join(result['errors'][:5]))
            resolved_inputs.append(handoff_path)
    if task_phase == "formal" and agent.get("requires_verified_claims"):
        supplied = []
        for path in resolved_inputs:
            if path.is_file() and path.suffix.lower() == ".json":
                try:
                    supplied.append(json.loads(path.read_text(encoding="utf-8-sig")))
                except (ValueError, OSError):
                    continue
        ledger = research_ledger if research_ledger is not None else next((data for data in supplied if isinstance(data, dict) and isinstance(data.get("claims"), list)), None)
        if not ledger or not ledger["claims"]:
            raise ValueError("abstract editor requires a claim ledger input")
        results = next((data for data in supplied if isinstance(data, dict) and isinstance(data.get("results"), list)), None)
        if not results or not results["results"]:
            raise ValueError("abstract editor requires a result index input")
        verified = {row.get("claim_id") for row in results["results"] if row.get("status") == "passed"}
        if any(row.get("critical") and (row.get("status") != "passed" or row.get("claim_id") not in verified)
               for row in ledger["claims"]):
            raise ValueError("abstract editor requires every core verified claim in the result index")
    protocol = contained(root, "system/skill-protocol.md")
    if not protocol.is_file():
        raise ValueError("missing shared skill protocol")
    if policy == "official_and_methods":
        for path in resolved_inputs:
            relative = path.relative_to(data_root).as_posix().split("/")
            if any(exemplar_guide("/".join(relative[index:])) for index in range(len(relative))):
                raise ValueError("reference policy excludes exemplar input: " + str(path))
    out.mkdir(parents=True, exist_ok=True)
    selected_paths = [{"id": s, "path": str(skill_paths[s]), **({"lock_sha256": skill_lock_digests[s]} if s in skill_lock_digests else {})} for s in selected]
    instructions = (
        f"Read {protocol} first, then {contained(root, agent['file'])}. "
        "Read each selected SKILL.md below and only the supporting references needed for this task. "
        "Use the supplied task objective and acceptance criteria; if absent, report that gap. "
        "Inspect dependencies before computation; knowledge availability is not runtime readiness. "
        "Write only to the assigned output directory. Return evidence paths, checks actually run, "
        "findings, uncertainty and remaining blockers. Never fabricate execution or human review."
    )
    if pipeline_context:
        instructions += f" Read pipeline workflow {pipeline_context['workflow']} and its contract. "
        instructions += "Structural audit is not semantic leakage clearance. Follow the data, solver and verifier gates."
    if task_phase == "exploratory":
        instructions += " Label outputs exploratory drafts. Keep compilation outputs in the assigned drafts/ directory."
    guides = [str(contained(root, guide)) for guide in agent.get("reference_guides", [])
              if policy == 'standard' or not exemplar_guide(contained(root, guide).relative_to(root).as_posix())]
    if policy == 'official_and_methods':
        instructions += " Reference policy official_and_methods applies to every role: use only official problem/data/rules and general methods or official tool documentation. Do not retrieve, read, delegate, or receive summaries of competition solution exemplars, award papers, or answer explanations from any year. Record actual searches and sources; skip exemplar-dependent steps."
    if guides:
        instructions += " Read the supplied reference_guides and apply only task-relevant lessons."
        if policy == 'standard':
            instructions += " Historical examples are neither official rules nor evidence for current results."
    palette_info = {}
    if role in ("artist3d", "matlab_artist", "visual_reviewer"):
        palette_path = contained(root, "templates/figures/palettes.json")
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from tools.palette_contract import build_palette
        anchors = json.loads(palette_path.read_text(encoding="utf-8"))["sequential"]["user_ember_v1"]
        table_bytes = b"".join(struct.pack(">d", value) for row in build_palette(anchors) for value in row)
        palette_info = {"palette_id": "user_ember_v1", "palette_sha256": hashlib.sha256(palette_path.read_bytes()).hexdigest(), "palette_table_sha256": hashlib.sha256(table_bytes).hexdigest(), "palette_path": str(palette_path)}
        instructions += " Palette changes invalidate dependent figures and final PDF review."
    return {"palette": palette_info, "reference_policy": policy, "role": role, "task_phase": task_phase,
            "formal_context": task_context, "role_file": str(contained(root, agent["file"])),
            "reference_guides": guides,
            "protocol": str(protocol), "skills": selected_paths,
            "inputs": [str(p) for p in resolved_inputs], "output": str(out), "outline": str(outline) if outline else None,
            "instructions": instructions,
            "pipeline": pipeline_context,
            "host_execution": "controller must call the real host subagent tool; this CLI does not spawn agents"}


def doctor(root):
    skills, _ = catalog(root)
    modules = sorted({m for s in skills.values() for m in s.get("python_modules", [])})
    available = {}
    for name in modules:
        try:
            available[name] = importlib.util.find_spec(name) is not None
        except (ValueError, ModuleNotFoundError):
            available[name] = False
    # Discovery is not a conversion test; actual calls can still be denied.
    import shutil
    converters = {'word_com': False, 'edge': bool(shutil.which('msedge') or shutil.which('msedge.exe'))}
    if sys.platform == 'win32':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r'Word.Application\CLSID'):
                converters['word_com'] = True
        except OSError:
            pass
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe') as key:
                    converters['edge'] = converters['edge'] or bool(winreg.QueryValue(key, None))
            except OSError:
                pass
    return {"report_conversion_discoverable_not_execution_tested": converters,
            "python": sys.version.split()[0], "executable": sys.executable,
            "bits": struct.calcsize("P") * 8, "platform": platform.platform(),
            "modules_discoverable_not_execution_tested": available,
            "host_agent_tools": "inspect in calling agent; not detectable by this CLI",
            "note": "No modules installed, imported or executed. Prefer 64-bit Python for scientific packages."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate")
    sub.add_parser("doctor")
    sub.add_parser("roles")
    res = sub.add_parser("resource")
    res.add_argument("skill")
    res.add_argument("path")
    pack = sub.add_parser("packet")
    pack.add_argument("role")
    pack.add_argument("--skills", nargs="*")
    pack.add_argument("--input", action="append", default=[])
    pack.add_argument("--output", required=True)
    pack.add_argument("--run-root", type=Path, help="Existing independent run directory; input and output paths are relative to it")
    pack.add_argument("--pipeline", choices=['ml-data'])
    pack.add_argument("--reference-policy", choices=["standard", "official_and_methods"])
    pack.add_argument("--config", type=Path, help="Runtime JSON containing local_skill_roots")
    pack.add_argument("--task-phase", choices=["formal", "exploratory"], default="formal")
    pack.add_argument("--research-plan", help="Run-relative frozen research plan for research and solver tasks")
    pack.add_argument("--writing-manifest", help="Run-relative formal writing manifest")
    pack.add_argument("--audit-ready", help="Run-relative audit readiness manifest for a full audit")
    ml_audit = sub.add_parser('ml-audit', help='Read-only CSV split/feature structural audit')
    ml_audit.add_argument('--contract', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            errors = validate(args.root)
            result = {"passed": not errors, "errors": errors}
            code = int(bool(errors))
        elif args.command == "packet":
            config = json.loads(args.config.read_text(encoding="utf-8-sig")) if args.config else {}
            result = packet(args.root, args.role, args.skills, args.input, args.output, pipeline=args.pipeline,
                            run_root=args.run_root, reference_policy=args.reference_policy,
                            local_skill_roots=config.get("local_skill_roots"), task_phase=args.task_phase,
                            research_plan=args.research_plan, writing_manifest=args.writing_manifest,
                            audit_ready=args.audit_ready)
            code = 0
        elif args.command == 'ml-audit':
            result = ml_module().audit(args.root, args.contract)
            code = int(not result['passed'])
        elif args.command == "doctor":
            result, code = doctor(args.root), 0
        elif args.command == "resource":
            result, code = {"path": str(resource(args.root, args.skill, args.path)), "executed": False}, 0
        else:
            result, code = read_json(args.root, "registry/agents.json"), 0
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return code
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
