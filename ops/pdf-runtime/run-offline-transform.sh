#!/usr/bin/env bash
# Offline transform runner. Host orchestration and authenticated artifact fetch stay outside.
set -euo pipefail
image=${EVIDENCE_LAB_PDF_RUNTIME_IMAGE:?missing immutable image}
[[ "$image" =~ ^ghcr\.io/dusandvorak-byte/ai-advocate-evidence-lab/pdf-runtime@sha256:[0-9a-f]{64}$ ]]
[[ ( "$GITHUB_EVENT_NAME" == push || "$GITHUB_EVENT_NAME" == workflow_dispatch ) && "$GITHUB_REF" == refs/heads/main && "$GITHUB_REPOSITORY" == dusandvorak-byte/ai-advocate-evidence-lab ]]
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
[[ $# == 1 && ( "$1" == engine || "$1" == harden ) ]]
font=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
printf '%s  %s\n' ae7b7855e115a5966d8b1b3f80f254ccc117ec86f9965e202ee2940453837280 "$font" | sha256sum --check --status
args=(run --rm --pull never --user "$(id -u):$(id -g)" --network none --read-only --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,size=2g -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e ImageOS=immutable-pdf-runtime -e "ImageVersion=$image" -v "$GITHUB_WORKSPACE:$GITHUB_WORKSPACE:ro" -v "$font:/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:ro" -w "$GITHUB_WORKSPACE")
if [[ "$1" == engine ]]; then
  exec docker "${args[@]}" "$image" python3 scripts/pdf_audit_engine_fingerprint.py
fi
policy="$RUNNER_TEMP/evidence-lab-private-redaction-policy.json"
test "$EVIDENCE_LAB_PRIVATE_REDACTION_POLICY" = "$policy"
test -f "$policy" && test ! -L "$policy" && test "$(stat -c %a "$policy")" = 600
test -n "$EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY"
for name in web project-memory; do
  test -d "$GITHUB_WORKSPACE/$name" && test ! -L "$GITHUB_WORKSPACE/$name"
  args+=(-v "$GITHUB_WORKSPACE/$name:$GITHUB_WORKSPACE/$name:rw")
done
args+=(-v "$policy:$policy:ro")
for name in canonical-documents-2026-prebuild.json pinned-late-baseline prior-transform-evidence; do
  path="$RUNNER_TEMP/$name"
  if [[ -e "$path" ]]; then
    test ! -L "$path"
    args+=(-v "$path:$path:ro")
  fi
done
capture="$RUNNER_TEMP/pdf-transform-capture"
if [[ -d "$capture" ]]; then
  test ! -L "$capture"
  args+=(-v "$capture:$capture:rw")
fi
if [[ -n "${EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2:-}" ]]; then
  v2="$RUNNER_TEMP/evidence-lab-private-redaction-policy-v2.json"
  test "$EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2" = "$v2"
  test -f "$v2" && test ! -L "$v2" && test "$(stat -c %a "$v2")" = 600
  test -n "$EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2_HMAC_KEY"
  args+=(-v "$v2:$v2:ro" -e EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2 -e EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2_HMAC_KEY)
fi
for name in GITHUB_ACTIONS GITHUB_EVENT_NAME GITHUB_REF GITHUB_REPOSITORY GITHUB_WORKFLOW_REF GITHUB_RUN_ID GITHUB_RUN_ATTEMPT GITHUB_SHA GITHUB_WORKSPACE RUNNER_TEMP EVIDENCE_LAB_PRIVATE_REDACTION_POLICY EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY EVIDENCE_LAB_ENFORCE_LATE_PINS EVIDENCE_LAB_PINNED_LATE_BASELINE EVIDENCE_LAB_CANONICAL_REGISTRY EVIDENCE_LAB_PDF_TRANSFORM_MODE EVIDENCE_LAB_TRANSFORM_CAPTURE EVIDENCE_LAB_PRIOR_TRANSFORM_ROOT; do
  if [[ -v "$name" ]]; then args+=(-e "$name"); fi
done
exec docker "${args[@]}" "$image" python3 scripts/harden-public-pdf-privacy.py
