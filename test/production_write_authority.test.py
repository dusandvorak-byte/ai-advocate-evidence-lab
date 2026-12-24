#!/usr/bin/env python3
"""Fail closed if production Cloudflare write authority escapes the Publisher workflow.

This guard is intentionally narrow: it governs credential reachability and production
mutation entry points. D1 becoming the canonical runtime data model is a separate
migration; until then no other workflow may acquire authority to mutate production D1/R2.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
PUBLISHER = WORKFLOWS / "cannainsider-publish.yml"

def require(ok, message):
    if not ok:
        raise SystemExit(message)

publisher = PUBLISHER.read_text(encoding="utf-8")
require("environment: cannainsider-production" in publisher, "publisher lost protected production environment")
require("CLOUDFLARE_API_TOKEN" in publisher, "publisher lost production Cloudflare credential")
require("CLOUDFLARE_D1_API_TOKEN" in publisher, "publisher lost isolated D1 credential")
require("concurrency:" in publisher and "evidence-lab-production" in publisher,
        "publisher lost serialized production transaction")

for path in sorted(WORKFLOWS.glob("*.yml")) + sorted(WORKFLOWS.glob("*.yaml")):
    if path == PUBLISHER:
        continue
    text = path.read_text(encoding="utf-8")
    require("CLOUDFLARE_API_TOKEN" not in text and "CLOUDFLARE_D1_API_TOKEN" not in text,
            f"production Cloudflare write credential escaped Publisher: {path.relative_to(ROOT)}")
    require("environment: cannainsider-production" not in text,
            f"protected production environment escaped Publisher: {path.relative_to(ROOT)}")

# The reviewed R2 mutation implementation is callable only when the Publisher injects
# its protected credential. Keep direct production R2 writes centralized here.
r2_writer = ROOT / "cannainsider3" / "sync-public-mirrors.py"
r2 = r2_writer.read_text(encoding="utf-8")
require('"r2","object"' in r2, "reviewed R2 writer entry point missing")

for path in ROOT.rglob("*"):
    if not path.is_file() or path == r2_writer or ".git" in path.parts:
        continue
    if path.suffix not in {".py", ".mjs", ".js", ".sh", ".yml", ".yaml"}:
        continue
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    # Block newly introduced Wrangler R2 object mutation commands outside the reviewed writer.
    if re.search(r"\br2\s+object\s+(?:put|delete)\b", text, re.I):
        raise SystemExit(f"direct R2 mutation outside reviewed Publisher writer: {path.relative_to(ROOT)}")

print("production write authority: Publisher only")
