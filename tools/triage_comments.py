"""Triage partner order comments into business-rule categories.

Thin wrapper: the logic lives in the order-review plugin's connector package
(order-review/connector/order_review/triage.py), so the plugin, the evals and
this script all run the same rules.

Usage:
    python tools/triage_comments.py <data_dir> <out_csv>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "order-review" / "connector"))

from order_review.triage import main  # noqa: E402

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
