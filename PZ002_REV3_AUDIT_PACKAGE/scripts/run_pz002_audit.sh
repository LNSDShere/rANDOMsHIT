#!/bin/sh
# ============================================================================
# PZ-002 AUDIT RUNNER — audit round 3 (directive item 8)
#
# Runs the corrected design-assertion suite TWICE in a clean environment
# (empty environment variables except PATH/HOME; python -I isolated mode),
# verifies the two runs are byte-identical on stdout and on all emitted
# manifest digests, then runs the INDEPENDENT dataset checker (8.8(c)).
# Captures complete stdout, stderr, exit codes, and environment details.
#
# Clean-environment definition used here (declared):
#   env -i PATH=<python dir>:/usr/bin:/bin HOME=<home>  <python> -I <script>
# ============================================================================
set -u
ROOT=/home/z/my-project
DL=$ROOT/download
PY=$(command -v python3)
PYBIN=$(dirname "$PY")
CLEANENV="env -i PATH=$PYBIN:/usr/bin:/bin HOME=$ROOT"
META=$DL/pz002_assertion_run_metadata.txt

: > "$META"
log() { printf '%s\n' "$*" | tee -a "$META"; }

log "PZ-002 design-audit run — clean environment (audit round 3)"
log "runner      : $0"
log "date -u     : $(date -u '+%Y-%m-%dT%H:%M:%SZ')  (wall-clock; stdout is kept timestamp-free)"
log "host kernel : $(uname -srmo)"
log "host cpu    : $(uname -m), $(getconf _NPROCESSORS_ONLN 2>/dev/null || echo '?') cores"
log "python path : $PY"
log "python -VV  : $("$PY" -VV 2>&1)"
log "clean cmd   : $CLEANENV \"$PY\" -I <script>"
log "locale      : $(locale 2>/dev/null | grep -E 'LC_ALL|LANG' | tr '\n' '; ')"
log ""

run_one() { # $1 = stdout path, $2 = stderr path
  $CLEANENV "$PY" -I "$ROOT/scripts/pz002_design_assertions.py" \
    > "$1" 2> "$2"
  echo $?
}

log "--- RUN 1 of 2 (design assertions, clean env) ---"
EC1=$(run_one "$DL/pz002_assertion_stdout.txt" "$DL/pz002_assertion_stderr.txt")
log "exit code   : $EC1"
log "stdout sha  : $(sha256sum "$DL/pz002_assertion_stdout.txt" | cut -d' ' -f1)"
MAN1=$(cd "$DL/pz002_manifests" && sha256sum *.jsonl manifest_index.json | sha256sum | cut -d' ' -f1)
log "manifests sha (aggregate) : $MAN1"
log ""

log "--- RUN 2 of 2 (byte-identical rerun check) ---"
EC2=$(run_one "$DL/pz002_assertion_stdout_run2.txt" "$DL/pz002_assertion_stderr_run2.txt")
MAN2=$(cd "$DL/pz002_manifests" && sha256sum *.jsonl manifest_index.json | sha256sum | cut -d' ' -f1)
if diff -q "$DL/pz002_assertion_stdout.txt" "$DL/pz002_assertion_stdout_run2.txt" > /dev/null 2>&1; then
  DIFFOUT="stdout byte-identical: YES"
else
  DIFFOUT="stdout byte-identical: NO"
fi
log "exit code   : $EC2"
log "$DIFFOUT"
log "manifests sha (aggregate) : $MAN2"
log "manifests identical after rerun: $([ "$MAN1" = "$MAN2" ] && echo YES || echo NO)"
log "stderr run1 bytes: $(wc -c < "$DL/pz002_assertion_stderr.txt")  stderr run2 bytes: $(wc -c < "$DL/pz002_assertion_stderr_run2.txt")"
log ""

log "--- INDEPENDENT CHECKER (8.8(c), clean env) ---"
$CLEANENV "$PY" -I "$ROOT/scripts/pz002_manifest_verifier.py" \
  > "$DL/pz002_verifier_stdout.txt" 2> "$DL/pz002_verifier_stderr.txt"
ECV=$?
log "exit code   : $ECV"
log "stdout sha  : $(sha256sum "$DL/pz002_verifier_stdout.txt" | cut -d' ' -f1)"
log ""

log "--- SUMMARY ---"
log "assertions run1: $(grep -c '  PASS  ' "$DL/pz002_assertion_stdout.txt") PASS, $(grep -c '  FAIL  ' "$DL/pz002_assertion_stdout.txt") FAIL, exit $EC1"
log "assertions run2: $(grep -c '  PASS  ' "$DL/pz002_assertion_stdout_run2.txt") PASS, $(grep -c '  FAIL  ' "$DL/pz002_assertion_stdout_run2.txt") FAIL, exit $EC2"
log "checker        : $(grep -c '  PASS  ' "$DL/pz002_verifier_stdout.txt") PASS, $(grep -c '  FAIL  ' "$DL/pz002_verifier_stdout.txt") FAIL, exit $ECV"
log "records        : $(cat "$DL/pz002_manifests"/*.jsonl | wc -l) across $(ls "$DL/pz002_manifests"/*.jsonl | wc -l) dataset files"
log "STOP: design-audit boundary reached. No training/scoring/experiments."
