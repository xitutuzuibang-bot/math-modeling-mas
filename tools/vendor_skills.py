"""Fetch vetted pinned skill source, never run downloaded programs."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "scientific": {"repo": "K-Dense-AI/scientific-agent-skills", "commit": "593377bb048752abb0152deab9fbb1083a6087df", "license_path": "LICENSE.md", "skills": "exploratory-data-analysis statistical-analysis statistical-power experimental-design uncertainty-and-units sympy statsmodels scikit-learn pymc pymoo networkx simpy matplotlib seaborn scientific-visualization scientific-writing literature-review citation-management peer-review scientific-critical-thinking hypothesis-generation scientific-brainstorming shap polars geopandas markitdown matlab".split()},
    "context": {"repo": "muratcankoylan/Agent-Skills-for-Context-Engineering", "commit": "9ff0c99108b36d3b886defd825d8ac1f47dba374", "license_path": "LICENSE", "skills": "multi-agent-patterns filesystem-context context-compression evaluation memory-systems tool-design context-degradation".split()},
    "superpowers": {"repo": "obra/superpowers", "commit": "b739a8af570e10a95898f2bdf6cec97467fa6c12", "license_path": "LICENSE", "skills": "dispatching-parallel-agents verification-before-completion systematic-debugging test-driven-development".split()},
    "discovery": {"repo": "vercel-labs/skills", "commit": "a80e4c9d12d607631249d4d7d059f835d4b2f13a", "license_path": "LICENSE", "skills": ["find-skills"]},
}

MODULES = {
    "exploratory-data-analysis": [], "statistical-analysis": ["numpy", "scipy", "statsmodels", "pingouin"],
    "statistical-power": ["scipy", "statsmodels"], "experimental-design": [],
    "uncertainty-and-units": ["numpy", "scipy", "pint", "uncertainties"], "sympy": ["sympy"], "statsmodels": ["statsmodels"],
    "scikit-learn": ["sklearn"], "pymc": ["pymc", "arviz"], "pymoo": ["pymoo"],
    "networkx": ["networkx"], "simpy": ["simpy"], "matplotlib": ["matplotlib"],
    "seaborn": ["seaborn"], "scientific-visualization": ["matplotlib", "PIL"],
    "shap": ["shap"], "polars": ["polars"], "geopandas": ["geopandas"], "markitdown": ["markitdown"],
}

ROLES = {
    "controller": ("主控", "multi-agent-patterns filesystem-context context-compression evaluation memory-systems tool-design context-degradation dispatching-parallel-agents verification-before-completion find-skills", "filesystem-context multi-agent-patterns"),
    "research": ("题意与文献", "literature-review citation-management scientific-critical-thinking markitdown hypothesis-generation", "literature-review"),
    "data": ("数据分析", "exploratory-data-analysis scikit-learn polars statistical-analysis statsmodels uncertainty-and-units geopandas markitdown", "exploratory-data-analysis uncertainty-and-units"),
    "modeler": ("模型设计", "scientific-brainstorming hypothesis-generation experimental-design uncertainty-and-units sympy statistical-analysis networkx pymoo", "scientific-brainstorming uncertainty-and-units"),
    "solver": ("计算求解", "sympy statsmodels scikit-learn pymc pymoo networkx simpy matlab polars geopandas systematic-debugging test-driven-development", "systematic-debugging"),
    "verifier": ("独立验证", "verification-before-completion scientific-critical-thinking statistical-analysis statistical-power uncertainty-and-units sympy shap scikit-learn evaluation systematic-debugging experimental-design", "verification-before-completion uncertainty-and-units"),
    "writer": ("论文与图表", "scientific-writing scientific-visualization matplotlib seaborn citation-management markitdown", "scientific-writing scientific-visualization"),
    "auditor": ("最终审计", "peer-review evaluation verification-before-completion scientific-critical-thinking uncertainty-and-units citation-management", "peer-review verification-before-completion"),
}


def fetch(url):
    for attempt in range(4):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Codex-MathModeling-Skills"})
            with urllib.request.urlopen(request, timeout=45) as response:
                return response.read()
        except Exception:
            if attempt == 3:
                raise
            time.sleep(attempt + 1)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    lock = {"checked_date": "2026-10-21", "sources": []}
    jobs, skills, file_lock = [], [], []
    for source_id, source in SOURCES.items():
        repo, commit = source["repo"], source["commit"]
        meta = json.loads(fetch(f"https://api.github.com/repos/{repo}"))
        tree = json.loads(fetch(f"https://api.github.com/repos/{repo}/git/trees/{commit}?recursive=1"))
        if tree.get("truncated"):
            raise RuntimeError(f"truncated source tree: {repo}")
        raw = f"https://raw.githubusercontent.com/{repo}/{commit}"
        license_local = f"references/licenses/{source_id}-LICENSE.txt"
        data = fetch(f"{raw}/{source['license_path']}")
        destination = ROOT / license_local
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        file_lock.append({"path": license_local, "sha256": hashlib.sha256(data).hexdigest(), "source": source_id})
        lock["sources"].append({"id": source_id, "repo": repo, "commit": commit,
                                "stars": meta["stargazers_count"], "stars_scope": "repository, not individual skill",
                                "license": meta.get("license", {}).get("spdx_id"), "license_file": license_local,
                                "pushed_at": meta["pushed_at"], "archived": meta["archived"]})
        for name in source["skills"]:
            prefix = f"skills/{name}/"
            entries = [e for e in tree["tree"] if e["type"] == "blob" and e["path"].startswith(prefix)]
            if not any(e["path"] == prefix + "SKILL.md" for e in entries):
                raise RuntimeError(f"missing skill: {source_id}/{name}")
            for entry in entries:
                if entry["mode"] == "120000":
                    raise RuntimeError(f"symlink not accepted: {entry['path']}")
                relative = Path(entry["path"][len(prefix):])
                if relative.name.lower().startswith("readme"):
                    relative = relative.with_name("SOURCE-NOTES" + relative.name[6:])
                local = Path("skills") / source_id / name / relative
                if not (ROOT / local).resolve().is_relative_to(ROOT.resolve()):
                    raise RuntimeError("unsafe source path")
                jobs.append((f"{raw}/{entry['path']}", local.as_posix(), entry["sha"], source_id, entry["path"]))
            skills.append({"id": name, "entry": f"skills/{source_id}/{name}/SKILL.md", "source": source_id,
                           "upstream": f"https://github.com/{repo}/blob/{commit}/{prefix}SKILL.md",
                           "python_modules": MODULES.get(name, []), "availability": "source_vendored_not_runtime_certified",
                           "installs": None, "installs_note": "not independently locked; see research notes for rounded site observations"})
    print(f"Fetching {len(jobs)} files for {len(skills)} skills", flush=True)

    def download(job):
        url, local, git_sha, source_id, original = job
        data = fetch(url)
        actual = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if actual != git_sha:
            raise RuntimeError(f"upstream git blob mismatch: {original}")
        destination = ROOT / local
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        return {"path": local, "sha256": hashlib.sha256(data).hexdigest(), "git_blob": git_sha,
                "source": source_id, "original_path": original}

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        for count, result in enumerate(pool.map(download, jobs), start=1):
            file_lock.append(result)
            if count % 100 == 0:
                print(f"Verified and saved {count}/{len(jobs)} source files", flush=True)
    agents = [{"id": name, "name": values[0], "file": f"agents/{name}.md", "skills": values[1].split(),
               "default_skills": values[2].split()} for name, values in ROLES.items()]
    write_json(ROOT / "registry/skills.json", {"skills": skills})
    write_json(ROOT / "registry/agents.json", {"required_roles": list(ROLES), "agents": agents})
    write_json(ROOT / "registry/file-lock.json", {"files": sorted(file_lock, key=lambda e: e["path"])})
    write_json(ROOT / "references/source-lock.json", lock)
    print(json.dumps({"skills": len(skills), "agents": len(agents), "locked_files": len(file_lock)}), flush=True)
    # Preserve the user-requested writing/3D layer on a full source rebuild.
    from extend_visual_skills import extend
    extend()


if __name__ == "__main__":
    main()
