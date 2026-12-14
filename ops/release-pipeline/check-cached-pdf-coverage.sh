#!/usr/bin/env bash
# Read-only exact cache coverage check; no network, token or PDF scanner.
set -euo pipefail
image=${EVIDENCE_LAB_PDF_RUNTIME_IMAGE:?missing immutable image}
[[ "$image" =~ ^ghcr\.io/dusandvorak-byte/ai-advocate-evidence-lab/pdf-runtime@sha256:[0-9a-f]{64}$ ]]
[[ "$GITHUB_EVENT_NAME" == push && "$GITHUB_REF" == refs/heads/main && "$GITHUB_REPOSITORY" == dusandvorak-byte/ai-advocate-evidence-lab ]]
test "$(git -C "$GITHUB_WORKSPACE" rev-parse --verify HEAD)" = "$GITHUB_SHA"
policy="$RUNNER_TEMP/evidence-lab-private-redaction-policy.json"
receipt="$RUNNER_TEMP/routine-publication-prepared.json"
cache="$RUNNER_TEMP/incremental-pdf-facts"
font=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
printf '%s  %s\n' ae7b7855e115a5966d8b1b3f80f254ccc117ec86f9965e202ee2940453837280 "$font" | sha256sum -c
test "$EVIDENCE_LAB_PRIVATE_REDACTION_POLICY" = "$policy"
test -f "$policy" && test ! -L "$policy" && test "$(stat -c %a "$policy")" = 600
test -n "$EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY"
test -f "$receipt" && test ! -L "$receipt"
test -d "$cache" && test ! -L "$cache" && test "$(stat -c %a "$cache")" = 700
test "$EVIDENCE_LAB_INCREMENTAL_FINAL_AUDIT" = 1
test "$EVIDENCE_LAB_INCREMENTAL_CACHE_DIR" = "$cache"
# Git lineage checks run on the trusted runner, not in the decoder image.
mode=$(python3 ops/release-pipeline/cache_coverage.py --classify)
case "$mode" in
  normal)
    printf '%s\n' '{"event":"final-pdf-cache-preflight","presentation_only":false,"fresh_scans_performed":0,"release_authorized":false}'
    exit 0 ;;
  presentation) ;;
  *) exit 1 ;;
esac
args=(run --rm --pull never --user "$(id -u):$(id -g)" --network none --read-only --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,size=2g -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONUNBUFFERED=1 -e EVIDENCE_LAB_OFFLINE_FRAGMENT=1 -e ImageOS=immutable-pdf-runtime -e "ImageVersion=$image")
args+=(-v "$GITHUB_WORKSPACE:$GITHUB_WORKSPACE:ro" -v "$policy:$policy:ro" -v "$receipt:$receipt:ro" -v "$cache:$cache:ro" -v "$font:/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:ro" -w "$GITHUB_WORKSPACE")
if [[ -n "${EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2:-}" ]]; then
  v2="$RUNNER_TEMP/evidence-lab-private-redaction-policy-v2.json"
  test "$EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2" = "$v2"
  test -f "$v2" && test ! -L "$v2" && test "$(stat -c %a "$v2")" = 600
  test -n "$EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2_HMAC_KEY"
  args+=(-v "$v2:$v2:ro" -e EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2 -e EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2_HMAC_KEY)
fi
for name in GITHUB_ACTIONS GITHUB_EVENT_NAME GITHUB_REF GITHUB_REPOSITORY GITHUB_WORKFLOW_REF GITHUB_RUN_ID GITHUB_RUN_ATTEMPT GITHUB_SHA GITHUB_WORKSPACE RUNNER_TEMP EVIDENCE_LAB_PRIVATE_REDACTION_POLICY EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY EVIDENCE_LAB_INCREMENTAL_FINAL_AUDIT EVIDENCE_LAB_INCREMENTAL_CACHE_DIR EVIDENCE_LAB_CANONICAL_REGISTRY EVIDENCE_LAB_PUBLICATION_ROOT; do
  args+=(-e "$name")
done
docker "${args[@]}" "$image" python3 ops/release-pipeline/cache_coverage.py --offline "$mode"
