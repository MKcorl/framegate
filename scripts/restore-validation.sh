#!/usr/bin/env bash
# Use only in a disposable checkout, after packaging the product.
set -euo pipefail
source_dir=${1:?supply a local checkout of the v0.5.0 archive}
revision=6517a5feee1d19ae74f0c0eced2df6831df0f4b3
protocol_dir=${2:?supply a checkout of the independent protocol}
protocol=055219023d41943d99c0d796bb930be1c4bc6d61
test -f tools/build/cli/moon.pkg
test "$(git -C "$protocol_dir" rev-parse HEAD)" = "$protocol"
test "$(git -C "$protocol_dir" rev-parse HEAD:scripts)" = 873bbbbd7e02d23de8efa1f7f08265b9758bf57c
test "$(git -C "$protocol_dir" rev-parse HEAD:examples)" = 965fbe073e8522c18dcd70810880bf89eb719087
test "$(git -C "$source_dir" rev-parse HEAD)" = "$revision"
test "$(git -C "$source_dir" rev-parse HEAD:bench)" = c88aec3eca44d3ac4a692183666c7cb9b728255d
paths=(bench scripts/holdout_cli.py scripts/holdout_oracle.py scripts/holdout_prepare.py)
references=(
  scripts/compare-release.py scripts/public-check.py
  scripts/real_batch.py scripts/real_contract.py scripts/real_contract_test.py
  scripts/real_media.py scripts/real_reference.py
  scripts/native-creator.py scripts/native-links.py scripts/native-parity.py
  scripts/seam-test.py scripts/seam-fixtures/check-origin.py
  examples/hd30/public_controls.py examples/hd30/check_mp4.py examples/browser/verify.py
)
# Validate both source revisions and all destinations before extracting anything.
for dir in scripts scripts/seam-fixtures examples examples/hd30 examples/browser; do
  [[ -d "$dir" && ! -L "$dir" ]] || exit 1
done
for path in "${paths[@]}" "${references[@]}"; do
  if [[ -e "$path" || -L "$path" ]]; then
    echo "Refusing to overwrite $path" >&2
    exit 1
  fi
done
git -C "$source_dir" archive --format=tar "$revision" "${paths[@]}" | tar -xf -
git -C "$protocol_dir" archive --format=tar "$protocol" "${references[@]}" | tar -xf -
echo "Restored validation inputs from $revision and $protocol"
