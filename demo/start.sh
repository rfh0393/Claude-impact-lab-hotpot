#!/usr/bin/env bash
# Start the demo: fresh mock export, clean working file, connector on :8765.
# Then, in a second terminal from the repo root:
#   claude --plugin-dir order-review
# and type /order-review:review-orders
set -euo pipefail
cd "$(dirname "$0")/.."
python3 demo/make_mock_data.py
rm -rf demo/site/working   # every run starts from an empty working file
cd order-review/connector
echo "Connector on http://127.0.0.1:8765/mcp (Ctrl+C to stop)"
exec python3 -m order_review.mcp_server --root ../../demo/site --http "${PORT:-8765}"
