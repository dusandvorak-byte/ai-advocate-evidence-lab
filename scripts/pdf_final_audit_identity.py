"""Dependency-scoped identity for final PDF machine facts, not transforms.

The immutable runtime, policy contracts, executables and authenticated policy
are still bound. This scope deliberately includes the entire audit entrypoint
and generator/legacy dispatch dependencies, not only individual scan functions.
Unknown dynamic loaders, ambiguous local imports, or new unsupported package
layouts disable the narrow identity (caller uses the conservative identity).
"""
import ast
from pathlib import Path
from pdf_audit_engine_fingerprint import ROOT, canonical_hash, engine_payload

ROOTS = (
    "scripts/audit-release-evidence-sliced.py",
    "scripts/audit-release-evidence-2026-11-13.py",
    "scripts/pdf_audit_incremental.py",
    "scripts/pdf_final_audit_identity.py",
    "ops/shard-planning/cost_planner.py",
    "ops/shard-transfer/production_transport.py",
)
SEARCH_DIRS = ("scripts", "ops/shard-planning", "ops/shard-transfer")
EXTRA_FILES = ("ops/pdf-runtime/run-offline-fragment.sh",)
# Reviewed dynamic dispatches in the current audit. New/changed dynamic
# dispatch is not silently allowed to use the narrowed fingerprint.
DYNAMIC = {
    "scripts/audit-release-evidence-sliced.py": {
        "importlib.util.spec_from_file_location('evidence_release_audit', AUDIT_PATH)",
        "spec.loader.exec_module(audit)",
        "importlib.util.spec_from_file_location('cost_planner', planner_path)",
        "planner_spec.loader.exec_module(planner)",
        "__import__('re')",
    },
    "scripts/audit-release-evidence-2026-11-13.py": {
        "__import__('threading')",
        "runpy.run_path(str(ROOT / script), run_name=f'audit_{Path(script).stem}')",
        "runpy.run_path(str(ROOT / generator), run_name='id68_fidelity_rebuild')",
    },
    "ops/shard-transfer/production_transport.py": {
        "importlib.util.spec_from_file_location('transport_audit', ROOT / 'scripts/audit-release-evidence-2026-11-13.py')",
        "spec.loader.exec_module(audit)",
    },
}
DYNAMIC_NAMES = {"run_path", "run_module", "spec_from_file_location", "import_module",
                 "exec_module", "load_module", "SourceFileLoader", "SourcelessFileLoader",
                 "__import__", "exec", "eval", "compile"}


def dependency_paths(root=ROOT):
    root = Path(root).resolve()
    pending = list(ROOTS)
    seen = set()
    # Resolve local module imports, including the two explicit legacy search
    # paths. A new local package or a collision is not silently ignored.
    search = [root, *(root / d for d in SEARCH_DIRS)]
    while pending:
        rel = pending.pop()
        if rel in seen:
            continue
        path = root / rel
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("missing or unsafe audit dependency")
        seen.add(rel)
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=rel)
        for node in ast.walk(tree):
            modules = []
            if isinstance(node, ast.Import):
                modules = [n.name for n in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    raise ValueError("unsupported relative audit import")
                modules = [node.module] if node.module else []
            for name in modules:
                top = name.split(".")[0]
                candidates = [p / (top + ".py") for p in search if (p / (top + ".py")).is_file()]
                packages = [p / top for p in search if (p / top).is_dir()]
                if packages or len(candidates) > 1:
                    raise ValueError("ambiguous or unsupported local audit module")
                if candidates:
                    pending.append(candidates[0].relative_to(root).as_posix())
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                # The historical generators are named as literal paths in the
                # audited code. Track those targets even though runpy is dynamic.
                value = node.value
                if value.startswith(("scripts/", "ops/")) and value.endswith(".py"):
                    pending.append(value)
            if isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
                if name in DYNAMIC_NAMES and ast.unparse(node) not in DYNAMIC.get(rel, set()):
                    raise ValueError("unreviewed dynamic audit dependency")
    for rel in EXTRA_FILES:
        p = root / rel
        if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root):
            raise ValueError("missing audit execution wrapper")
        seen.add(rel)
    return sorted(seen)


def final_audit_payload(root=ROOT):
    # Reuse the full existing runtime identity calculation. Only repository
    # source scope changes; do not remove or loosen any runtime or policy pin.
    paths = dependency_paths(root)
    payload = engine_payload(root, script_paths=paths)
    payload["schema"] = "final-audit-dependency-scope-v1"
    return payload


def final_audit_fingerprint(root=ROOT):
    try:
        return canonical_hash(final_audit_payload(root))
    except (OSError, ValueError, SyntaxError):
        # A dependency we cannot prove is not a cache hit. Do not silently
        # fall back to a narrower approximation; full legacy identity only.
        from pdf_audit_engine_fingerprint import engine_fingerprint
        print("Final audit dependency scope unavailable; using conservative full identity.", flush=True)
        return engine_fingerprint(root)
