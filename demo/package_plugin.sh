#!/usr/bin/env bash
# Zip the plugin (manifest, .mcp.json, skills) for upload in claude.ai
# Customize > Plugins. The connector prototype is not part of the zip.
set -euo pipefail
cd "$(dirname "$0")/../order-review"
out=../demo/order-review-plugin.zip
rm -f "$out"
zip -qr "$out" .claude-plugin .mcp.json README.md skills -x '*.DS_Store'
echo "Wrote demo/order-review-plugin.zip"
