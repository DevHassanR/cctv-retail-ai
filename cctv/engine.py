"""The AI: empty-shelf gaps (fine-tuned YOLO11n), misplaced items (product detector + shelf-category classifier + owner's shelf rules),
checkout queue (YOLO11 person detector + ByteTrack + zone), and people features (occupancy, heatmap, unattended counter, after-hours)."""
import os, time, collections
import cv2, numpy as np
from ultralytics import YOLO
from .alerts import Alerter
from .people import People

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RED, GREEN, WHITE, DARK, AMBER, BLUE = (52, 52, 235), (110, 200, 60), (255, 255, 255), (30, 24, 20), (0, 170, 255), (235, 160, 40)

def _rows(boxes, H):
    ys = sorted(((b[1] + b[3]) / 2, i) for i, b in enumerate(boxes)); row = {}; r = 0; last = None
    for y, i in ys:
        if last is None or y - last > 0.07 * H: r += 1
        row[i] = r; last = y
    return row

def _text(img, s, x, y, scale=0.6, color=WHITE, bg=DARK, th=1, pad=5):
    (w, h), b = cv2.getTextSize(s, cv2.FONT_HERSHEY_SIMPLEX, scale, th)
    x = int(max(0, min(x, img.shape[1] - w - 2 * pad))); y = int(max(h + 2 * pad, y))
    cv2.rectangle(img, (x, y - h - 2 * pad), (x + w + 2 * pad, y + b), bg, -1)
    cv2.putText(img, s, (x + pad, y - pad + 1), cv2.FONT_HERSHEY_SIMPLEX, scale, color, th, cv2.LINE_AA)

def _panel(img, title, rows, u):
    x, y, w = int(14 * u), int(14 * u), int(300 * u); lh = int(30 * u); h = int(40 * u) + lh * len(rows)
    ov = img.copy(); cv2.rectangle(ov, (x, y), (x + w, y + h), DARK, -1); cv2.addWeighted(ov, 0.78, img, 0.22, 0, img)
    cv2.putText(img, title, (x + int(12 * u), y + int(26 * u)), cv2.FONT_HERSHEY_SIMPLEX, 0.6 * u, (200, 200, 200), max(1, int(u)), cv2.LINE_AA)
    for i, (k, v, c) in enumerate(rows):
        yy = y + int(40 * u) + lh * i + int(20 * u)
        cv2.putText(img, k, (x + int(12 * u), yy), cv2.FONT_HERSHEY_SIMPLEX, 0.62 * u, WHITE, max(1, int(u)), cv2.LINE_AA)
        (tw, _), _ = cv2.getTextSize(v, cv2.FONT_HERSHEY_SIMPLEX, 0.75 * u, max(2, int(2 * u)))
        cv2.putText(img, v, (x + w - tw - int(12 * u), yy), cv2.FONT_HERSHEY_SIMPLEX, 0.75 * u, c, max(2, int(2 * u)), cv2.LINE_AA)

def _alert(img, slot, head, sub, u):
    H, W = img.shape[:2]; w = int(min(W - 28 * u, 560 * u)); h = int(70 * u); x = W - w - int(14 * u); y = int(14 * u) + slot * (h + int(10 * u))
    blink = int(time.time() * 2) % 2 == 0
    cv2.rectangle(img, (x, y), (x + w, y + h), RED if blink else (40, 40, 200), -1)
    cv2.putText(img, "! " + head, (x + int(14 * u), y + int(30 * u)), cv2.FONT_HERSHEY_SIMPLEX, 0.85 * u, WHITE, max(2, int(2 * u)), cv2.LINE_AA)
    cv2.putText(img, sub, (x + int(14 * u), y + int(58 * u)), cv2.FONT_HERSHEY_SIMPLEX, 0.55 * u, WHITE, max(1, int(u)), cv2.LINE_AA)

MODES = {   # what each --mode turns on
    "all": ("empty_shelf", "misplaced", "queue", "people"), "both": ("empty_shelf", "misplaced", "queue", "people"),
    "shelf": ("empty_shelf", "misplaced"), "empty": ("empty_shelf",), "misplaced": ("misplaced",), "queue": ("queue", "people"), "people": ("people",),
}

def features(cfg):
    on = set(MODES.get(cfg.get("mode", "all"), MODES["all"]))
    for k, v in (cfg.get("features") or {}).items():
        if v is False: on.discard(k)
    if not cfg.get("misplaced", {}).get("zones"): on.discard("misplaced")   # no shelf rules yet
    return on

class Engine:
    def __init__(self, cfg):
        self.cfg = cfg; self.mode = cfg.get("mode", "all"); self.on = features(cfg)
        s, q = cfg.get("shelf", {}), cfg.get("queue", {})
        self.shelf_on = "empty_shelf" in self.on; self.queue_on = "queue" in self.on; self.people_on = "people" in self.on; self.mis_on = "misplaced" in self.on
        self.shelf_conf = float(s.get("confidence", 0.35)); self.min_gaps = int(s.get("alert_min_gaps", 1)); self.shelf_hold = float(s.get("alert_after_seconds", 3))
        self.limit = int(q.get("alert_threshold", 5)); self.spc = float(q.get("seconds_per_customer", 45)); self.q_hold = float(q.get("alert_after_seconds", 2))
        self.counter_name = q.get("alert_text", "OPEN ANOTHER COUNTER"); self.zone_n = q.get("zone") or []; self.anchor = q.get("anchor", "feet")
        self.person_conf = float(q.get("confidence", 0.35)); self.imgsz_p = int(q.get("imgsz", 640))
        dev = cfg.get("device", "cpu")
        if self.shelf_on: self.shelf = YOLO(os.path.join(HERE, s.get("weights", "models/shelf_best.pt")))
        if self.mis_on:
            from .misplaced import ShelfChecker
            self.checker = ShelfChecker(cfg, HERE, dev)
        self.people = People(cfg) if self.people_on else None
        if self.queue_on or self.people_on:   # COCO-pretrained person detector (included in models/; if missing, Ultralytics downloads it)
            pm = q.get("person_model", "models/yolo11s.pt"); pp = os.path.join(HERE, pm)
            self.person = YOLO(pp if os.path.exists(pp) else os.path.basename(pm))
        self.dev = dev; self.alerter = Alerter(cfg)
        self.qhist = collections.deque(maxlen=9); self.dwell = {}; self.q_over_since = None; self.gap_since = None; self.t_last = None; self.fps = 0.0
        self.stats = {}

    def zone_px(self, W, H):
        return np.array([(int(x * W), int(y * H)) for x, y in self.zone_n], np.int32) if len(self.zone_n) >= 3 else None

    def process(self, frame, t=None):
        """t = timestamp in seconds (video time for files, wall clock for live). Alerts need the condition to hold for N seconds."""
        tc = time.time(); t0 = tc if t is None else t; img = frame.copy(); H, W = img.shape[:2]; u = max(0.6, W / 1280); alerts = []; panel = []
        if self.shelf_on:
            r = self.shelf(frame, imgsz=480, conf=self.shelf_conf, device=self.dev, verbose=False)[0]
            boxes = r.boxes.xyxy.cpu().numpy().tolist(); rows = _rows(boxes, H)
            ov = img.copy()
            for (x0, y0, x1, y1) in boxes: cv2.rectangle(ov, (int(x0), int(y0)), (int(x1), int(y1)), RED, -1)
            cv2.addWeighted(ov, 0.22, img, 0.78, 0, img)
            for i, (x0, y0, x1, y1) in enumerate(boxes):
                cv2.rectangle(img, (int(x0), int(y0)), (int(x1), int(y1)), RED, max(2, int(3 * u)))
                _text(img, "EMPTY  Row %d" % rows[i], x0, y0 - 2, 0.5 * u, WHITE, RED, max(1, int(u)))
            n = len(boxes); worst = None
            if boxes:
                tot = collections.Counter(); [tot.update({rows[i]: b[2] - b[0]}) for i, b in enumerate(boxes)]; worst = tot.most_common(1)[0][0]
            panel += [("Empty gaps", str(n), (120, 120, 255) if n else (160, 230, 140)), ("Rows affected", str(len(set(rows.values()))), WHITE)]
            if n >= self.min_gaps:
                self.gap_since = t0 if self.gap_since is None else self.gap_since
                if t0 - self.gap_since >= self.shelf_hold:
                    alerts.append(("SHELF EMPTY - Row %d" % worst, "%d gap(s) found - restock now" % n))
                    self.alerter.fire("shelf_empty", "Row %d: %d empty gap(s) on the shelf. Restock it." % (worst, n), {"gaps": n, "row": worst}, t0, img)
            else: self.gap_since = None
            self.stats.update(gaps=n, worst_row=worst)
        if self.mis_on:
            res, due = self.checker.step(frame, t0); self.checker.draw(img, res, u)
            nw = sum(len(r["wrong"]) for r in res)
            panel.append(("Wrong-shelf items", str(nw), (120, 120, 255) if nw else (160, 230, 140)))
            for zname, msg, k in due:
                alerts.append(("FIX %s" % zname.upper(), msg.split(": ", 1)[1].replace(" Go fix it.", "")))
                self.alerter.fire("misplaced:" + zname, msg, {"zone": zname, "items": k}, t0, img)
            self.stats.update(misplaced=nw)
        if self.queue_on or self.people_on:
            zone = self.zone_px(W, H)
            r = self.person.track(frame, persist=True, tracker="bytetrack.yaml", classes=[0], imgsz=self.imgsz_p, conf=self.person_conf, device=self.dev, verbose=False)[0]
            xy = r.boxes.xyxy.cpu().numpy(); ids = r.boxes.id.cpu().numpy().astype(int).tolist() if r.boxes.id is not None else [None] * len(xy)
            inside = 0; seen = set()
            if zone is not None and self.queue_on:
                ov = img.copy(); cv2.fillPoly(ov, [zone], BLUE); cv2.addWeighted(ov, 0.18, img, 0.82, 0, img); cv2.polylines(img, [zone], True, BLUE, max(2, int(2 * u)))
            feet = [((x0 + x1) / 2, y1) for x0, y0, x1, y1 in xy]
            for (x0, y0, x1, y1), tid in zip(xy, ids):
                if not self.queue_on:
                    cv2.rectangle(img, (int(x0), int(y0)), (int(x1), int(y1)), AMBER, max(1, int(2 * u))); continue
                p = ((x0 + x1) / 2, y1 if self.anchor == "feet" else (y0 + y1) / 2)
                inz = zone is None or cv2.pointPolygonTest(zone, (float(p[0]), float(p[1])), False) >= 0
                c = AMBER if inz else (180, 180, 180); cv2.rectangle(img, (int(x0), int(y0)), (int(x1), int(y1)), c, max(1, int(2 * u)))
                if inz:
                    inside += 1
                    if tid is not None:
                        seen.add(tid); self.dwell.setdefault(tid, t0)
                        _text(img, "%ds" % (t0 - self.dwell[tid]), x0, y0 - 2, 0.45 * u, DARK, AMBER, 1, 3)
            for k in list(self.dwell):
                if k not in seen: self.dwell.pop(k)
            self.qhist.append(inside); q = int(round(float(np.median(self.qhist)))) if self.queue_on else 0
            if self.people_on:
                rows, pal = self.people.update(img.shape, feet, t0, q)
                panel += rows
                for kind, head, sub, msg in pal:
                    alerts.append((head, sub)); self.alerter.fire(kind, msg, {"people": len(feet)}, t0, img)
                self.stats.update(people=len(feet))
        if self.queue_on:
            wait = q * self.spc; over = q > self.limit
            panel += [("People in zone" if zone is not None else "People (no zone set)", str(q), (120, 120, 255) if over else WHITE),
                      ("Est. wait*", "%d:%02d" % divmod(int(wait), 60), WHITE), ("Alert above", str(self.limit), (200, 200, 200))]
            if over:
                self.q_over_since = t0 if self.q_over_since is None else self.q_over_since
                if t0 - self.q_over_since >= self.q_hold:
                    alerts.append((self.counter_name, "queue %d > limit %d - est. wait %d:%02d" % ((q, self.limit) + divmod(int(wait), 60))))
                    self.alerter.fire("queue_long", "%d people in the checkout line (limit %d), about %d:%02d wait. Open another counter." % ((q, self.limit) + divmod(int(wait), 60)), {"queue": q, "est_wait_s": wait}, t0, img)
            else: self.q_over_since = None
            self.stats.update(queue=q, est_wait_s=wait)
        dt_ = time.time() - tc; self.fps = 0.8 * self.fps + 0.2 * (1 / max(dt_, 1e-3)) if self.fps else 1 / max(dt_, 1e-3)
        panel.append(("AI speed", "%.0f ms" % (dt_ * 1000), (200, 200, 200)))
        _panel(img, "CCTV RETAIL AI", panel, u)
        for i, (h, s) in enumerate(alerts): _alert(img, i, h, s, u)
        ts = time.strftime("%Y-%m-%d %H:%M:%S") if t is None else "video %d:%05.2f" % (t // 60, t % 60)
        foot = "%s   |  *wait = people x %ds per customer (estimate)" % (ts, self.spc) if self.queue_on else ts
        _text(img, foot, int(10 * u), H - int(10 * u), 0.5 * u, WHITE, DARK, 1)
        self.stats.update(alerts=[a[0] for a in alerts], ms=round(dt_ * 1000))
        return img, dict(self.stats)
