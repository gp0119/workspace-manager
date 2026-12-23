#!/bin/zsh
set -euo pipefail

SCRIPT_DIR="${0:A:h}"
export PYTHONPATH="${SCRIPT_DIR}/src${PYTHONPATH:+:$PYTHONPATH}"

exec /usr/bin/python3 -m workspace_manager "$@"
