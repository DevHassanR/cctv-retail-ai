import json, os, copy
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(HERE, "config.json")
DEFAULT = {
    "camera_name": "camera 1",
    "mode": "both",
    "device": "cpu",
    "shelf": {"weights": "models/shelf_best.pt", "confidence": 0.35, "alert_min_gaps": 1, "alert_after_seconds": 3},
    "queue": {"person_model": "models/yolo11s.pt", "confidence": 0.35, "imgsz": 640, "zone": [], "anchor": "feet",
              "alert_threshold": 5, "seconds_per_customer": 45, "alert_after_seconds": 2, "alert_text": "OPEN ANOTHER COUNTER"},
    "alerts": {"cooldown_seconds": 60, "csv_log": "", "webhook_url": "", "telegram_bot_token": "", "telegram_chat_id": ""}
}
def _merge(a, b):
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict): _merge(a[k], v)
        else: a[k] = v
    return a
def load(path=PATH):
    cfg = copy.deepcopy(DEFAULT)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f: _merge(cfg, json.load(f))
    return cfg
def save(cfg, path=PATH):
    with open(path, "w", encoding="utf-8") as f: json.dump(cfg, f, indent=2)
