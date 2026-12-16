#!/usr/bin/env bash
# Dialog driver of the spec-033 skills benchmark (contracts/benchmark.md, research R4).
#
# Runs inside the AI image with the task folder mounted read-only at
# /home/pwuser/task. Simulates a supervised authoring session: message 1 asks
# for the first draft and stops; message 2 is the operator's follow-up request
# in the SAME session (--continue), then the quality gate and cep_package.
#
# Usage: dialog_session.sh <TASK_NAME>
set -euo pipefail

TASK_NAME="${1:?usage: dialog_session.sh <TASK_NAME>}"
TASK_DIR=/home/pwuser/task
MODEL="${OPENCODE_MODEL:?OPENCODE_MODEL must be set}"

cd /home/pwuser/tests
[ -f "$TASK_DIR/message1.txt" ] || { echo "dialog_session: missing $TASK_DIR/message1.txt" >&2; exit 2; }
[ -f "$TASK_DIR/message2.txt" ] || { echo "dialog_session: missing $TASK_DIR/message2.txt" >&2; exit 2; }

echo "dialog_session: [1/2] first draft ($TASK_NAME, model $MODEL)"
opencode run -m "$MODEL" --title "$TASK_NAME" "$(cat "$TASK_DIR/message1.txt")"

echo "dialog_session: [2/2] follow-up request"
opencode run -m "$MODEL" --continue "$(cat "$TASK_DIR/message2.txt")"

# The harness scores from artifacts; this line only helps a human reading the log.
pkg="$(ls /home/pwuser/results/"$TASK_NAME"-*.tar.gz 2>/dev/null || true)"
echo "dialog_session: done; package: ${pkg:-none}"
