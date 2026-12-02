"""Alert outputs: on-screen (always), CSV log, webhook (JSON POST), Telegram bot. Webhook/Telegram are OFF unless configured."""
import csv, json, os, time, threading, datetime as dt

class Alerter:
    def __init__(self, cfg):
        a = cfg.get("alerts", {})
        self.csv_path = a.get("csv_log") or None
        self.webhook = a.get("webhook_url") or None
        self.tg_token = a.get("telegram_bot_token") or None
        self.tg_chat = a.get("telegram_chat_id") or None
        self.cooldown = float(a.get("cooldown_seconds", 60))
        self.camera = cfg.get("camera_name", "camera 1")
        self.snap_dir = a.get("snapshot_dir", "alerts")    # a picture of every alert is kept here ("" = off)
        self._last = {}; self.history = []

    def fire(self, kind, message, data=None, now=None, image=None):
        """Send an alert if this kind wasn't sent in the last `cooldown` seconds. Returns True if sent."""
        now = time.time() if now is None else now
        if kind in self._last and now - self._last[kind] < self.cooldown: return False
        self._last[kind] = now
        rec = {"time": dt.datetime.now().isoformat(timespec="seconds"), "camera": self.camera, "type": kind, "message": message}
        rec.update(data or {})
        if image is not None and self.snap_dir:
            try:
                import cv2
                os.makedirs(self.snap_dir, exist_ok=True)
                fn = os.path.join(self.snap_dir, "%s_%s.jpg" % (dt.datetime.now().strftime("%Y%m%d_%H%M%S"), "".join(c if c.isalnum() else "_" for c in kind)))
                cv2.imwrite(fn, image, [cv2.IMWRITE_JPEG_QUALITY, 85]); rec["snapshot"] = fn
            except Exception as e: print("snapshot failed:", e)
        self.history.append(rec)
        print("[ALERT] %s  %s  %s" % (rec["time"], kind, message), flush=True)
        if self.csv_path: self._csv(rec)
        if self.webhook or (self.tg_token and self.tg_chat): threading.Thread(target=self._send, args=(rec,), daemon=True).start()
        return True

    def _csv(self, rec):
        new = not os.path.exists(self.csv_path)
        os.makedirs(os.path.dirname(os.path.abspath(self.csv_path)), exist_ok=True)
        with open(self.csv_path, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new: w.writerow(["time", "camera", "type", "message", "details"])
            w.writerow([rec["time"], rec["camera"], rec["type"], rec["message"], json.dumps({k: v for k, v in rec.items() if k not in ("time", "camera", "type", "message")})])

    def _send(self, rec):
        import requests
        try:
            if self.webhook: requests.post(self.webhook, json=rec, timeout=8)
        except Exception as e: print("webhook failed:", e)
        try:
            if self.tg_token and self.tg_chat:
                requests.post("https://api.telegram.org/bot%s/sendMessage" % self.tg_token,
                              data={"chat_id": self.tg_chat, "text": "\U0001F6A8 %s | %s\n%s" % (rec["camera"], rec["type"], rec["message"])}, timeout=8)
        except Exception as e: print("telegram failed:", e)
