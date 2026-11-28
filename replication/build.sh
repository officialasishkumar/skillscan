#!/bin/sh
# Assemble the anonymised replication package for review (and, after
# acceptance, for Zenodo). Output: replication/build/skillscan-replication.zip
#
# Run after `make all` and `python pipeline/release_derived.py`.
set -eu
cd "$(dirname "$0")/.."
OUT=replication/build/skillscan-replication
rm -rf replication/build
mkdir -p "$OUT/data/release" "$OUT/paper"

cp -R skillscan pipeline tests scripts results "$OUT/"
cp Makefile requirements.txt "$OUT/"
cp replication/README.md "$OUT/README.md"
cp LICENSE-DATA "$OUT/LICENSE-DATA"
sed 's/^Copyright (c) .*/Copyright (c) 2026 The authors/' LICENSE > "$OUT/LICENSE"
cp data/release/skills.parquet data/release/references.parquet "$OUT/data/release/"
cp paper/main.tex paper/references.bib "$OUT/paper/"
find "$OUT" -name '__pycache__' -type d -prune -exec rm -rf {} +
find "$OUT" -name '.DS_Store' -delete

# Refuse to build if anything identifies the author.
if grep -R -n -i -E "asish|officialasishkumar|hyderabad|agentslint|whittle|NopeCharon" "$OUT"; then
  echo "identifying text found; not packaging" >&2
  exit 1
fi

(cd replication/build && zip -qr skillscan-replication.zip skillscan-replication)
du -sh replication/build/skillscan-replication.zip
