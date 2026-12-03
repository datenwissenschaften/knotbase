import json
from pathlib import Path

from backend.config import DATA_DIR


def get_scraped_layout(chatbot_id: str) -> dict[str, str]:
    """Load the newest layout snapshot produced by the website crawler."""
    if not chatbot_id or Path(chatbot_id).name != chatbot_id:
        return {}
    crawl_root = Path(DATA_DIR) / "crawls" / chatbot_id
    if not crawl_root.is_dir():
        return {}

    snapshots = list(crawl_root.glob("*/_layout.json"))
    if not snapshots:
        return {}
    try:
        snapshot = max(snapshots, key=lambda path: path.stat().st_mtime)
        value = json.loads(snapshot.read_text(encoding="utf-8"))
    except (OSError, TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}
