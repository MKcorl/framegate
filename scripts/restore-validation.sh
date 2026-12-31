#!/usr/bin/env bash
# Use only in a disposable checkout, after packaging the product.
set -euo pipefail
source_dir=${1:?supply a local checkout of the v0.5.0 archive}
revision=6517a5feee1d19ae74f0c0eced2df6831df0f4b3
test -f scripts/compare-release.py
test "$(git -C "$source_dir" rev-parse HEAD)" = "$revision"
test "$(git -C "$source_dir" rev-parse HEAD:bench)" = c88aec3eca44d3ac4a692183666c7cb9b728255d
paths=(bench scripts/holdout_cli.py scripts/holdout_oracle.py scripts/holdout_prepare.py)
for path in "${paths[@]}"; do
  if [[ -e "$path" || -L "$path" ]]; then
    echo "Refusing to overwrite $path" >&2
    exit 1
  fi
done
git -C "$source_dir" archive --format=tar "$revision" "${paths[@]}" | tar -xf -
echo "Restored validation inputs from $revision"
