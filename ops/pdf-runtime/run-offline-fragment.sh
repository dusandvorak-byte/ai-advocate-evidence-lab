#!/usr/bin/env bash
# Trusted offline final PDF fragment checks. No token, network or writeable source mount.
set -euo pipefail
image=${EVIDENCE_LAB_PDF_RUNTIME_IMAGE:?missing immutable image}
[[ "$image" =~ ^ghcr\.io/dusandvorak-byte/ai-advocate-evidence-lab/pdf-runtime@sha256:[0-9a-f]{64}$ ]]
[[ ( "$GITHUB_EVENT_NAME" == push || "$GITHUB_EVENT_NAME" == workflow_dispatch ) && "$GITHUB_REF" == refs/heads/main && "$GITHUB_REPOSITORY" == dusandvorak-byte/ai-advocate-evidence-lab ]]
test "$(git -C "$GITHUB_WORKSPACE" rev-parse --verify HEAD^{commit})" = "$GITHUB_SHA"
test "$(git -C "$GITHUB_WORKSPACE" cat-file -t "$GITHUB_SHA")" = commit
test "$(cat "$GITHUB_WORKSPACE/.git/HEAD")" = "$GITHUB_SHA"
! git -C "$GITHUB_WORKSPACE" symbolic-ref -q HEAD
[[ $# == 1 && ( "$1" == generated || "$1" == incremental || "$1" == a10-policy ) || $# == 3 && "$1" == pdf-shard && "$2" =~ ^([0-9]|1[0-5])$ && "$3" == 16 ]]
font=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
printf '%s  %s\n' ae7b7855e115a5966d8b1b3f80f254ccc117ec86f9965e202ee2940453837280 "$font" | sha256sum -c
policy="$RUNNER_TEMP/evidence-lab-private-redaction-policy.json"
test "$EVIDENCE_LAB_PRIVATE_REDACTION_POLICY" = "$policy"
test -f "$policy" && test ! -L "$policy" && test "$(stat -c %a "$policy")" = 600
test -n "$EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY"
mkdir -p "$GITHUB_WORKSPACE/review-artifacts/release-audit-fragments"
args=(run --rm --pull never --user "$(id -u):$(id -g)" --network none --read-only --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,size=2g -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e EVIDENCE_LAB_OFFLINE_FRAGMENT=1 -e ImageOS=immutable-pdf-runtime -e "ImageVersion=$image")
args+=(-v "$GITHUB_WORKSPACE:$GITHUB_WORKSPACE:ro" -v "$GITHUB_WORKSPACE/review-artifacts/release-audit-fragments:$GITHUB_WORKSPACE/review-artifacts/release-audit-fragments:rw" -v "$policy:$policy:ro" -v "$font:/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:ro" -w "$GITHUB_WORKSPACE")
if [[ "$1" == a10-policy ]]; then
  [[ "$GITHUB_JOB" == a10-policy-readonly && "$GITHUB_EVENT_NAME" == workflow_dispatch ]]
  input="$RUNNER_TEMP/a10-policy-input"
  test -d "$input" && test ! -L "$input" && test "$(stat -c %a "$input")" = 700
  args+=(-v "$input:$input:ro" -e A10_PROOF_RUN -e A10_PROOF_SHA -e GITHUB_JOB -e EVIDENCE_LAB_PDF_RUNTIME_IMAGE -e EVIDENCE_LAB_RUNTIME_ENGINE_SHA256)
fi
if [[ "$1" == incremental ]]; then
  cache="$RUNNER_TEMP/incremental-pdf-facts"
  test "$EVIDENCE_LAB_INCREMENTAL_FINAL_AUDIT" = 1
  test "$EVIDENCE_LAB_INCREMENTAL_CACHE_DIR" = "$cache"
  test -d "$cache" && test ! -L "$cache" && test "$(stat -c %a "$cache")" = 700
  args+=(-v "$cache:$cache:rw")
fi
if [[ "$1" == pdf-shard ]]; then
  args+=(-v "$RUNNER_TEMP/compact-shard-bundle:$RUNNER_TEMP/compact-shard-bundle:ro" -v "$RUNNER_TEMP/compact-shard-stage:$RUNNER_TEMP/compact-shard-stage:ro")
fi
if [[ -n "${EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2:-}" ]]; then
  v2="$RUNNER_TEMP/evidence-lab-private-redaction-policy-v2.json"
  test "$EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2" = "$v2"
  test -f "$v2" && test ! -L "$v2" && test "$(stat -c %a "$v2")" = 600
  test -n "$EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2_HMAC_KEY"
  args+=(-v "$v2:$v2:ro" -e EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2 -e EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_V2_HMAC_KEY)
fi
for name in GITHUB_ACTIONS GITHUB_EVENT_NAME GITHUB_REF GITHUB_REPOSITORY GITHUB_WORKFLOW_REF GITHUB_RUN_ID GITHUB_RUN_ATTEMPT GITHUB_SHA GITHUB_WORKSPACE RUNNER_TEMP EVIDENCE_LAB_PRIVATE_REDACTION_POLICY EVIDENCE_LAB_PRIVATE_REDACTION_POLICY_HMAC_KEY EVIDENCE_LAB_INCREMENTAL_FINAL_AUDIT EVIDENCE_LAB_INCREMENTAL_CACHE_DIR EVIDENCE_LAB_PDF_SHARD_WORKERS EVIDENCE_LAB_SHARD_COST_MEASURE EVIDENCE_LAB_SHARD_COST_SCHEDULE EVIDENCE_LAB_MINIMAL_SHARD_TRANSPORT EVIDENCE_LAB_SHARD_MANIFEST_SHA256 EVIDENCE_LAB_SHARD_BUNDLE EVIDENCE_LAB_CANONICAL_REGISTRY EVIDENCE_LAB_PUBLICATION_ROOT; do
  if [[ -v "$name" ]]; then args+=(-e "$name"); fi
done
if [[ "$1" == a10-policy ]]; then
  docker "${args[@]}" "$image" python3 scripts/a10-policy-readonly.py scan
else
  docker "${args[@]}" "$image" python3 scripts/audit-release-evidence-sliced.py "$@"
fi
