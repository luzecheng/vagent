#!/bin/zsh
set -eu
cd "${0:A:h}"
mkdir -p output
exec .venv/bin/vagent studio desk output --port 0 --open
