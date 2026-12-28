#!/usr/bin/env bash
# Create the tag and the release of the version in manifest.json, unless it exists.
set -euo pipefail

component=custom_components/utility_bills
version=$(jq -r .version "$component/manifest.json")
tag="v$version"
work=$(mktemp -d)

if gh release view "$tag" > /dev/null 2>&1; then
  echo "$tag is already released."
  exit 0
fi

if ! grep -qF "VERSION: Final = \"$version\"" "$component/const.py"; then
  echo "::error::const.py and manifest.json have different versions."
  exit 1
fi

awk -v heading="## $version" '
  $0 == heading { found = 1; next }
  /^## / { found = 0 }
  found
' CHANGELOG.md > "$work/notes.md"
if ! grep -q '[^[:space:]]' "$work/notes.md"; then
  echo "::error::CHANGELOG.md has no section \"## $version\"."
  exit 1
fi
cat >> "$work/notes.md" << END

**To install or update,** download \`utility_bills-$version.zip\` below and follow the [installation guide]($GITHUB_SERVER_URL/$GITHUB_REPOSITORY/blob/$tag/docs/installation.md).
END

zip="$work/utility_bills-$version.zip"
git archive --format=zip --output="$zip" HEAD custom_components docs README.md CHANGELOG.md LICENSE

gh release create "$tag" "$zip" \
  --target "$GITHUB_SHA" --title "Utility Bills $version" --notes-file "$work/notes.md"
