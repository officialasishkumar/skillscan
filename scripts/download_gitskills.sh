#!/bin/sh
# Download the GitSkills Parquet mirror (Hugging Face: mvaccargiu/gitskills,
# July 2026 collection; 31 artifacts shards, 45 artifact_siblings shards,
# 1 repos shard, 1 mining_runs shard; about 13.4 GB).
set -eu
cd "$(dirname "$0")/.."
DEST=data/raw/gitskills
REV=ebab17454a7c236f8f26b183567f1a126f42e3f8  # dataset revision used in the paper
BASE=https://huggingface.co/datasets/mvaccargiu/gitskills/resolve/$REV
mkdir -p "$DEST/data/artifacts" "$DEST/data/artifact_siblings" "$DEST/data/repos" "$DEST/data/mining_runs"
list="data/repos/part-00000.parquet data/mining_runs/part-00000.parquet"
for i in $(seq -f "%05g" 0 30); do list="$list data/artifacts/part-$i.parquet"; done
for i in $(seq -f "%05g" 0 44); do list="$list data/artifact_siblings/part-$i.parquet"; done
echo $list | tr ' ' '\n' | xargs -P 4 -n 1 sh -c '
  f=$0; out='"$DEST"'/$f
  test -s "$out" && exit 0
  curl -sfL --retry 5 -o "$out.part" "'"$BASE"'/$f" && mv "$out.part" "$out" || echo "FAILED $f"'
echo "check: $(ls $DEST/data/artifacts | grep -c 'parquet$')/31 artifacts, $(ls $DEST/data/artifact_siblings | grep -c 'parquet$')/45 siblings"
