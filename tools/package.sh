#!/usr/bin/env bash
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
source_sha="$(git rev-parse HEAD)"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Package requires a clean source checkout" >&2
  exit 2
fi
profile="${PROFILE:-quick}"
if [[ "$profile" != "quick" && "$profile" != "full" ]]; then
  echo "Unsupported release profile: $profile" >&2
  exit 2
fi
if [[ -e dist ]]; then
  echo "dist already exists. Use a fresh checkout for another candidate." >&2
  exit 2
fi
tag="${EQUITY_TAG:-v0.1.0-preview.1}"
if [[ ! "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+-preview\.[0-9]+$ ]]; then
  echo "Invalid preview tag: $tag" >&2
  exit 2
fi
stage="$(mktemp -d "$PWD/.package.XXXXXXXX")"
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/equity-field" "$stage/smoke" "$stage/verified"
git archive "$source_sha" | tar -xf - -C "$stage/equity-field"
printf '%s\n' "$source_sha" > "$stage/equity-field/SOURCE"
source_asset="equity-field-$tag-source.zip"
evidence_asset="equity-field-$tag-evidence.zip"
(cd "$stage" && zip -q -r "$source_asset" equity-field)
unzip -q "$stage/$source_asset" -d "$stage/smoke"
py="${PYTHON:-python3}"
(
  cd "$stage/smoke/equity-field"
  env -u PYTHONPATH make bootstrap acceptance SOURCE="$source_sha" PROFILE="$profile" PYTHON="$py" \
    ACCEPTANCE="$stage/verified" 2>&1 | tee "$stage/verified/acceptance.log"
  "$py" tools/bench.py --bundle "$stage/verified/demo" > "$stage/verified/bench-demo.json"
  "$py" tools/bench.py --bundle "$stage/verified/holdout" --repetitions 5 > "$stage/verified/bench-holdout.json"
  if [[ -n "${CHROME_PATH:-}" && -n "${EQUITY_PLAYWRIGHT:-}" ]]; then
    node tools/browser.mjs "$stage/verified/demo" "$stage/verified/holdout" "$stage/verified/browser"
  fi
)
(cd "$stage" && zip -q -r "$evidence_asset" verified)
cp "$stage/equity-field/docs/RELEASE.md" "$stage/release-notes.md"
printf '\nSource commit `%s`\n' "$source_sha" >> "$stage/release-notes.md"
(cd "$stage" && shasum -a 256 "$source_asset" "$evidence_asset" release-notes.md > SHA256SUMS.txt)
mkdir "$stage/delivery"
mv "$stage/$source_asset" "$stage/$evidence_asset" "$stage/release-notes.md" "$stage/SHA256SUMS.txt" "$stage/delivery/"
mv "$stage/delivery" dist
