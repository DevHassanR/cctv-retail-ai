import json, os, copy
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(HERE, "config.json")
DEFAULT = {
    "camera_name": "camera 1",
    "mode": "all",
    "device": "cpu",
    "shelf": {"weights": "models/shelf_best.pt", "confidence": 0.35, "alert_min_gaps": 1, "alert_after_seconds": 3},
    "queue": {"person_model": "models/yolo11s.pt", "confidence": 0.35, "imgsz": 640, "zone": [], "anchor": "feet",
              "alert_threshold": 5, "seconds_per_customer": 45, "alert_after_seconds": 2, "alert_text": "OPEN ANOTHER COUNTER"},
    "features": {"empty_shelf": True, "misplaced": True, "queue": True, "people": True},
    "misplaced": {"detector": "models/products_best.pt", "classifier": "models/shelf_cls.pt", "imgsz": 960, "detector_confidence": 0.30,
                  "min_confidence": 0.70, "reference_similarity": 0.85, "alert_after_seconds": 5, "check_every_seconds": 1.0, "alert_min_items": 1, "zones": []},
    "people": {"max_people": 0, "counter_zone": [], "counter_name": "Checkout counter", "unattended_after_seconds": 30,
               "only_when_customers_waiting": True, "closed_hours": "", "intrusion_after_seconds": 2},
    "alerts": {"cooldown_seconds": 60, "snapshot_dir": "alerts", "csv_log": "", "webhook_url": "", "telegram_bot_token": "", "telegram_chat_id": ""}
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
