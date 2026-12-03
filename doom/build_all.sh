#!/bin/bash
# Build every episode (long + short) and today's fact Reel. Images: Commons + FLUX on Replicate. No presenter, no Kaggle.
cd "$(dirname "$0")"
PY=.venv/bin/python
FLAGS="--no-ai --force --no-gpu"
for ep in 01 02 03 04 05 06 08 11 12 13 14; do
  echo "===== $ep long ====="; $PY -u make.py $ep $FLAGS || echo "!! $ep long FAILED"
  echo "===== $ep short ====="; $PY -u make.py $ep --short $FLAGS || echo "!! $ep short FAILED"
done
for ep in 07 09; do
  echo "===== $ep short ====="; $PY -u make.py $ep $FLAGS || echo "!! $ep FAILED"
done
echo "===== fact reel ====="; $PY -u make.py countdown $FLAGS || echo "!! fact reel FAILED"
echo ALL DONE
