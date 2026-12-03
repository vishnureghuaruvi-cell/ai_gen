#!/bin/bash
# One Short per episode (all parts joined, max 3 minutes). Free: no Claude, no Kaggle.
cd "$(dirname "$0")"
PY=.venv/bin/python
for ep in ${@:-01 02 03 04 05 06 08 11 12 13 14}; do
  echo "===== $ep full short ====="; $PY -u make.py $ep --short --full --no-ai --force --no-gpu || echo "!! $ep FAILED"
done
echo ALL DONE
