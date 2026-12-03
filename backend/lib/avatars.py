import os
import re
import base64
from backend.config import AVATAR_DIR, WIDGET_ICON_DIR

def store_avatar(chatbot_id: str, data_url: str) -> str:
    try:
        if not data_url: return ""
        if data_url.startswith("/api/public/avatar/"): return data_url
        if data_url.startswith(("http://", "https://")): return data_url
        match = re.match(r"^data:(image/(png|jpeg|jpg|webp|gif));base64,(.+)$", data_url)
        if not match: return data_url
        ext = "jpg" if match.group(2) == "jpeg" else match.group(2)
        b64_data = match.group(3)
        buffer = base64.b64decode(b64_data)
        if len(buffer) > 2 * 1024 * 1024: return ""
        os.makedirs(AVATAR_DIR, exist_ok=True)
        file_path = os.path.join(AVATAR_DIR, f"{chatbot_id}.{ext}")
        # Clean old ones
        for f in os.listdir(AVATAR_DIR):
            if f.startswith(f"{chatbot_id}."):
                try: os.remove(os.path.join(AVATAR_DIR, f))
                except: pass
        with open(file_path, "wb") as f:
            f.write(buffer)
        return f"/api/public/avatar/{chatbot_id}"
    except:
        return ""

def store_widget_icon(chatbot_id: str, data_url: str) -> str:
    try:
        if not data_url: return ""
        if data_url.startswith("/api/public/widget-icon/"): return data_url
        if data_url.startswith(("http://", "https://")): return data_url
        match = re.match(r"^data:(image/(png|jpeg|jpg|webp|gif));base64,(.+)$", data_url)
        if not match: return data_url
        ext = "jpg" if match.group(2) == "jpeg" else match.group(2)
        b64_data = match.group(3)
        buffer = base64.b64decode(b64_data)
        if len(buffer) > 1 * 1024 * 1024: return ""
        os.makedirs(WIDGET_ICON_DIR, exist_ok=True)
        file_path = os.path.join(WIDGET_ICON_DIR, f"{chatbot_id}.{ext}")
        # Clean old ones
        for f in os.listdir(WIDGET_ICON_DIR):
            if f.startswith(f"{chatbot_id}."):
                try: os.remove(os.path.join(WIDGET_ICON_DIR, f))
                except: pass
        with open(file_path, "wb") as f:
            f.write(buffer)
        return f"/api/public/widget-icon/{chatbot_id}"
    except:
        return ""
