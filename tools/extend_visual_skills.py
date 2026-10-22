"""Add pinned visual skills and the user's local shuorenhua package; never execute them."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil

from vendor_skills import ROOT, fetch, write_json

EXTRA_SOURCES = {
    "threejs": {"repo": "CloudAI-X/threejs-skills", "commit": "0e181866f095b5f06d005133876e926515390d95", "license": "LICENSE", "prefix": "skills/", "skills": "threejs-fundamentals threejs-geometry threejs-materials threejs-lighting threejs-shaders threejs-postprocessing threejs-performance".split()},
    "engineering": {"repo": "Soljourner/claude-engineering-skills", "commit": "1c3340ba171b475fb0ecd7b1699e41dac6acd986", "license": "LICENSE", "prefix": "skills/packages/", "skills": ["pyvista-visualization"]},
    "blender": {"repo": "ifBars/blender-agent-studio", "commit": "6ff97fad06d09f5885c941e0bbf3a8f429da3560", "license": "LICENSE", "prefix": "plugins/blender-agent-studio/skills/", "skills": ["blender-rendering-workflow", "blender-asset-validation"]},
}


def extend():
    skill_data = json.loads((ROOT / "registry/skills.json").read_text(encoding="utf-8"))
    agent_data = json.loads((ROOT / "registry/agents.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "registry/file-lock.json").read_text(encoding="utf-8"))
    source_data = json.loads((ROOT / "references/source-lock.json").read_text(encoding="utf-8"))
    extra_ids = set(EXTRA_SOURCES) | {"local-shuorenhua"}
    skills = [s for s in skill_data["skills"] if s.get("source") not in extra_ids]
    files = [f for f in lock["files"] if f.get("source") not in extra_ids]
    sources = [s for s in source_data["sources"] if s["id"] not in extra_ids]
    jobs = []
    for source_id, src in EXTRA_SOURCES.items():
        repo, commit = src["repo"], src["commit"]
        meta = json.loads(fetch(f"https://api.github.com/repos/{repo}"))
        tree = json.loads(fetch(f"https://api.github.com/repos/{repo}/git/trees/{commit}?recursive=1"))
        if tree.get("truncated"):
            raise ValueError("truncated upstream tree")
        raw = f"https://raw.githubusercontent.com/{repo}/{commit}"
        license_path = f"references/licenses/{source_id}-LICENSE.txt"
        blob = fetch(f"{raw}/{src['license']}")
        (ROOT / license_path).write_bytes(blob)
        files.append({"path": license_path, "sha256": hashlib.sha256(blob).hexdigest(), "source": source_id})
        sources.append({"id": source_id, "repo": repo, "commit": commit, "stars": meta["stargazers_count"], "stars_scope": "repository, not skill", "checked_date": "2026-10-22", "license": meta.get("license", {}).get("spdx_id"), "license_file": license_path, "pushed_at": meta["pushed_at"], "archived": meta["archived"]})
        for name in src["skills"]:
            prefix = src["prefix"] + name + "/"
            entries = [e for e in tree["tree"] if e["type"] == "blob" and e["path"].startswith(prefix)]
            if not any(e["path"] == prefix + "SKILL.md" for e in entries):
                raise ValueError(f"missing skill {name}")
            for entry in entries:
                if entry["mode"] == "120000":
                    raise ValueError("upstream symlink not accepted")
                rel = Path(entry["path"][len(prefix):])
                if rel.name.lower().startswith("readme"):
                    rel = rel.with_name("SOURCE-NOTES" + rel.name[6:])
                local = (Path("skills") / source_id / name / rel).as_posix()
                if not (ROOT/local).resolve().is_relative_to(ROOT.resolve()):
                    raise ValueError("unsafe path")
                jobs.append((f"{raw}/{entry['path']}", local, entry["sha"], source_id, entry["path"]))
            skills.append({"id": name, "entry": f"skills/{source_id}/{name}/SKILL.md", "source": source_id, "upstream": f"https://github.com/{repo}/blob/{commit}/{prefix}SKILL.md", "python_modules": ["pyvista", "vtk", "numpy"] if name == "pyvista-visualization" else [], "external_runtime": "Blender" if source_id == "blender" else "Three.js and browser" if source_id == "threejs" else None, "availability": "source_vendored_not_runtime_certified", "installs": None})

    def download(job):
        url, local, git_sha, source_id, original = job
        data = fetch(url)
        if hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest() != git_sha:
            raise ValueError(f"upstream blob mismatch: {original}")
        path = ROOT/local
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return {"path": local, "sha256": hashlib.sha256(data).hexdigest(), "git_blob": git_sha, "source": source_id, "original_path": original}

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        files.extend(pool.map(download, jobs))
    original = Path(os.environ.get("TASK_SHUORENHUA_SOURCE", str(Path.home() / ".codex/skills/shuorenhua")))
    destination = ROOT / "skills/local/shuorenhua"
    use = original if (original/"SKILL.md").is_file() else destination
    if not (use/"SKILL.md").is_file():
        raise ValueError("shuorenhua source unavailable; set TASK_SHUORENHUA_SOURCE")
    selected = [use/"SKILL.md", use/"LICENSE"]
    for folder in ("references", "evals", "assets"):
        if (use/folder).is_dir():
            selected.extend(p for p in (use/folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    for path in selected:
        if path.is_symlink() or not path.resolve().is_relative_to(use.resolve()):
            raise ValueError("local skill symlink not accepted")
        relative = path.relative_to(use)
        if relative.name.lower().startswith("readme"):
            relative = relative.with_name("SOURCE-NOTES" + relative.name[6:])
        target = destination/relative
        data = path.read_bytes()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        files.append({"path":target.relative_to(ROOT).as_posix(),"sha256":hashlib.sha256(data).hexdigest(),"source":"local-shuorenhua","original_path":path.relative_to(use).as_posix()})
    license_path="references/licenses/shuorenhua-LICENSE.txt"
    shutil.copyfile(destination/"LICENSE",ROOT/license_path)
    files.append({"path":license_path,"sha256":hashlib.sha256((ROOT/license_path).read_bytes()).hexdigest(),"source":"local-shuorenhua"})
    sources.append({"id":"local-shuorenhua","origin":"user-designated local skill snapshot","original_path":str(original),"license":"MIT","license_file":license_path,"stars":None,"checked_date":"2026-10-22"})
    skills.append({"id":"shuorenhua","entry":"skills/local/shuorenhua/SKILL.md","source":"local-shuorenhua","python_modules":[],"availability":"source_vendored","required_for":"paper prose, revision and final captions"})
    agents = {a["id"]:a for a in agent_data["agents"]}
    for name in ("writer","controller","auditor"):
        agents[name]["skills"] = list(dict.fromkeys(agents[name]["skills"]+["shuorenhua"]))
    agents["writer"].update(required_skills=["scientific-writing","shuorenhua"],requires_outline=True)
    agents["writer"]["default_skills"] = list(dict.fromkeys(agents["writer"]["default_skills"]+["shuorenhua"]))
    new = {
        "outliner": ("论文大纲", "scientific-writing scientific-brainstorming shuorenhua citation-management", "scientific-writing shuorenhua"),
        "style_editor": ("学术语言编辑", "shuorenhua scientific-writing citation-management", "shuorenhua scientific-writing"),
        "artist3d": ("三维科学绘图师", "scientific-visualization matplotlib uncertainty-and-units pyvista-visualization blender-rendering-workflow blender-asset-validation threejs-fundamentals threejs-geometry threejs-materials threejs-lighting threejs-shaders threejs-postprocessing threejs-performance", "scientific-visualization matplotlib"),
        "visual_reviewer": ("图像与配色审查", "scientific-visualization matplotlib scientific-critical-thinking verification-before-completion uncertainty-and-units blender-asset-validation threejs-performance", "scientific-visualization verification-before-completion"),
    }
    for name,(label,assigned,defaults) in new.items():
        agents[name]={"id":name,"name":label,"file":f"agents/{name}.md","skills":assigned.split(),"default_skills":defaults.split()}
    agents["outliner"]["required_skills"]=["scientific-writing","shuorenhua"]
    agents["style_editor"].update(required_skills=["shuorenhua"],requires_outline=True)
    write_json(ROOT/"registry/skills.json",{"skills":skills})
    write_json(ROOT/"registry/agents.json",{"agents":list(agents.values()),"required_roles":list(agents)})
    write_json(ROOT/"registry/file-lock.json",{"files":sorted(files,key=lambda r:r["path"])})
    write_json(ROOT/"references/source-lock.json",{"checked_date":"2026-10-22","sources":sources})
    print(json.dumps({"skills":len(skills),"roles":len(agents),"locked_files":len(files),"new_source_files":len(jobs)}),flush=True)


if __name__ == "__main__":
    extend()
