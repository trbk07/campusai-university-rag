"""Build the non-secret Lite identity used in CI and operator startup logs."""

from hashlib import sha256
import json
import re

import yaml


def lite_runtime_identity(root, manifest, environ):
    rag = root / "src/campusai/rag"
    llm_path = root / "configs/free_llm.yaml"
    groups = {
        "prompt_sources": (rag / "uet_answer.py", rag / "uet_nlu.py", rag / "uet_grounded.py"),
        "guard_sources": (rag / "uet_grounded.py", rag / "uet_evidence.py", rag / "uet_direct.py"),
        "runtime_configuration": (
            llm_path, root / "requirements-lite.txt", root / "Dockerfile.lite",
        ),
        "serving_sources": (
            *root.glob("src/campusai/**/*.py"), *root.glob("scripts/operations/*.py"),
            *root.glob("src/campusai/rag/data/uet_curricula.json"),
        ),
    }
    fingerprints = {}
    for group, paths in groups.items():
        files = {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest() for p in paths}
        fingerprints[group] = sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()

    commit = environ.get("RENDER_GIT_COMMIT") or environ.get("CAMPUSAI_MEASUREMENT_SOURCE_SHA", "")
    configured_llm = yaml.safe_load(llm_path.read_bytes())["llm"]
    return {
        "kind": "uet_lite_runtime_identity_v1",
        "source_commit": commit if re.fullmatch(r"[0-9a-f]{40}", commit) else None,
        "generation_mode": environ.get("CAMPUSAI_UET_GENERATION_MODE", "legacy_claims"),
        "multi_provider": False,
        "configured_provider": configured_llm["provider"],
        "configured_primary_model": configured_llm["model"],
        "index": {key: manifest[key] for key in (
            "deployment_profile", "corpus_id", "corpus_hash", "bm25_sha256", "sources_sha256",
        )},
        "fingerprints": fingerprints,
    }
