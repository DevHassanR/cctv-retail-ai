"""People features that re-use the person detector: store occupancy + busiest-areas heatmap,
unattended checkout counter, and after-hours intrusion."""
import datetime as dt
import cv2, numpy as np

def in_closed_hours(spec, now=None):
    """spec like "22:00-07:00" (can wrap past midnight). Empty = feature off."""
    if not spec or "-" not in spec: return False
    now = now or dt.datetime.now(); a, b = [dt.datetime.strptime(s.strip(), "%H:%M").time() for s in spec.split("-")]; t = now.time()
    return (a <= t < b) if a < b else (t >= a or t < b)

class People:
    def __init__(self, cfg):
        p = cfg.get("people", {}); self.p = p
        self.max_people = int(p.get("max_people", 0))                 # 0 = off
        self.counter_zone = p.get("counter_zone") or []; self.counter_name = p.get("counter_name", "Checkout counter")
        self.unattended_s = float(p.get("unattended_after_seconds", 30)); self.need_customers = bool(p.get("only_when_customers_waiting", True))
        self.closed = p.get("closed_hours", ""); self.intr_s = float(p.get("intrusion_after_seconds", 2))
        self.heat = None; self.empty_since = None; self.intr_since = None; self.over_since = None; self.peak = 0

    def update(self, frame_shape, feet, t, queue_count=0, now=None):
        """feet = list of (x, y) person floor points in pixels. Returns (panel rows, alerts list of (kind, head, sub, message))."""
        H, W = frame_shape[:2]; rows, alerts = [], []; n = len(feet); self.peak = max(self.peak, n)
        if self.heat is None or self.heat.shape != (H // 8, W // 8): self.heat = np.zeros((H // 8, W // 8), np.float32)
        for x, y in feet:
            xi, yi = int(min(W - 1, max(0, x)) // 8), int(min(H - 1, max(0, y)) // 8)
            if 0 <= yi < self.heat.shape[0] and 0 <= xi < self.heat.shape[1]: self.heat[yi, xi] += 1
        rows.append(("People in store view", str(n), (255, 255, 255)))
        if self.max_people > 0:
            over = n > self.max_people
            self.over_since = (self.over_since or t) if over else None
            if over and t - self.over_since >= 3:
                alerts.append(("too_crowded", "TOO CROWDED", "%d people (limit %d)" % (n, self.max_people), "%d people in view, above your limit of %d" % (n, self.max_people)))
        if len(self.counter_zone) >= 3:
            Z = np.array([(int(x * W), int(y * H)) for x, y in self.counter_zone], np.int32)
            staff = sum(1 for x, y in feet if cv2.pointPolygonTest(Z, (float(x), float(y)), False) >= 0)
            waiting = queue_count > 0 or not self.need_customers
            if staff == 0 and waiting:
                self.empty_since = self.empty_since if self.empty_since is not None else t
                gone = t - self.empty_since
                rows.append(("%s" % self.counter_name, "EMPTY %ds" % gone, (120, 120, 255)))
                if gone >= self.unattended_s:
                    alerts.append(("counter_unattended", "%s UNATTENDED" % self.counter_name.upper(), "nobody at the till for %ds, %d waiting" % (gone, queue_count),
                                   "%s has had nobody behind it for %d s while %d customer(s) wait" % (self.counter_name, gone, queue_count)))
            else:
                self.empty_since = None; rows.append((self.counter_name, "staffed" if staff else "-", (160, 230, 140)))
        if in_closed_hours(self.closed, now):
            if n > 0:
                self.intr_since = self.intr_since if self.intr_since is not None else t
                if t - self.intr_since >= self.intr_s:
                    alerts.append(("after_hours", "PERSON AFTER HOURS", "%d person(s) seen while closed (%s)" % (n, self.closed), "%d person(s) seen in the store while it is closed (%s)" % (n, self.closed)))
            else: self.intr_since = None
            rows.append(("Store closed", self.closed, (200, 200, 200)))
        return rows, alerts

    def heatmap(self, frame):
        """Busiest-areas picture: where people stood, red = most time."""
        if self.heat is None or self.heat.max() <= 0: return frame.copy()
        h = cv2.GaussianBlur(self.heat, (0, 0), 3); h = cv2.resize(h / h.max(), (frame.shape[1], frame.shape[0]))
        col = cv2.applyColorMap((h * 255).astype(np.uint8), cv2.COLORMAP_JET); a = np.clip(h * 1.6, 0, 0.65)[..., None]
        return (frame * (1 - a) + col * a).astype(np.uint8)
