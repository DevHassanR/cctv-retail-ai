"""Misplaced items: find every product on the shelf (product detector), sort each one into a shelf category
(category classifier), and check it against the categories the owner allowed for that shelf zone."""
import os, time, collections
import cv2, numpy as np

CATEGORIES = {   # classifier class -> words shown to the owner
    "drinks": "drinks",
    "coffee_tea": "coffee & tea",
    "food": "food & snacks",
    "cosmetics_cleaning": "cosmetics & cleaning (shampoo, soap, detergent)",
    "medicine": "medicine",
}
SHORT = {"drinks": "drinks", "coffee_tea": "coffee/tea", "food": "food", "cosmetics_cleaning": "cosmetics/cleaning", "medicine": "medicine"}
RED, GREEN, TEAL, WHITE, DARK = (52, 52, 235), (110, 200, 60), (180, 160, 0), (255, 255, 255), (30, 24, 20)

def label(k, short=True):
    """Words for a category (also works for your own categories from tools/train.py)."""
    return (SHORT if short else CATEGORIES).get(k, str(k).replace("_", " "))

def poly_px(poly, W, H):
    return np.array([(int(x * W), int(y * H)) for x, y in poly], np.int32)

def square_crop(img, box, pad=0.06, size=128):
    x0, y0, x1, y1 = box; w, h = x1 - x0, y1 - y0; H, W = img.shape[:2]
    c = img[int(max(0, y0 - pad * h)):int(min(H, y1 + pad * h)), int(max(0, x0 - pad * w)):int(min(W, x1 + pad * w))]
    m = max(c.shape[:2]); sq = np.full((m, m, 3), 114, np.uint8); oy, ox = (m - c.shape[0]) // 2, (m - c.shape[1]) // 2
    sq[oy:oy + c.shape[0], ox:ox + c.shape[1]] = c
    return cv2.resize(sq, (size, size), interpolation=cv2.INTER_LINEAR)

def plural(n, one, many=None): return "%d %s" % (n, one if n == 1 else (many or one + "s"))

class ShelfChecker:
    def __init__(self, cfg, here, device="cpu"):
        from ultralytics import YOLO
        m = cfg.get("misplaced", {}); self.cfg = m; self.dev = device
        self.det = YOLO(os.path.join(here, m.get("detector", "models/products_best.pt")))
        self.cls = YOLO(os.path.join(here, m.get("classifier", "models/shelf_cls.pt")), task="classify")
        self.names = self.cls.names
        self.det_conf = float(m.get("detector_confidence", 0.30)); self.imgsz = int(m.get("imgsz", 960))
        self.min_conf = float(m.get("min_confidence", 0.70)); self.hold = float(m.get("alert_after_seconds", 5))
        self.every = float(m.get("check_every_seconds", 1.0)); self.min_items = int(m.get("alert_min_items", 1))
        self.ref_sim = float(m.get("reference_similarity", 0.85)); self.here = here; self._refs = {}
        self.zones = m.get("zones", []); self.last_t = None; self.last = None; self.since = {}; self.hist = collections.defaultdict(lambda: collections.deque(maxlen=3))

    def products(self, frame):
        r = self.det(frame, imgsz=self.imgsz, conf=self.det_conf, max_det=600, device=self.dev, verbose=False)[0]
        return r.boxes.xyxy.cpu().numpy(), r.boxes.conf.cpu().numpy()

    def _net(self):
        if not hasattr(self, "_m"):
            import torch
            self._torch = torch; self._m = self.cls.model.float().eval(); self._feat = {}
            self._m.model[-1].pool.register_forward_hook(lambda mod, i, o: self._feat.__setitem__("f", o.flatten(1)))
        return self._m

    def classify(self, frame, boxes):
        """Category + confidence + a 'what it looks like' fingerprint (embedding) for every box."""
        if len(boxes) == 0: return [], np.zeros((0,)), np.zeros((0, 1280), np.float32)
        net = self._net(); torch = self._torch; cl, pr, em = [], [], []
        crops = np.stack([cv2.cvtColor(square_crop(frame, b), cv2.COLOR_BGR2RGB) for b in boxes])
        with torch.no_grad():
            for i in range(0, len(crops), 64):
                x = torch.from_numpy(crops[i:i + 64]).permute(0, 3, 1, 2).float() / 255
                out = net(x); out = out[0] if isinstance(out, (list, tuple)) else out
                p = out if float(out.sum(1).mean()) > 0.99 and float(out.min()) >= 0 else out.softmax(1)
                c = p.argmax(1); cl += [self.names[int(k)] for k in c]; pr += p.max(1).values.tolist()
                f = self._feat["f"]; em.append((f / f.norm(dim=1, keepdim=True).clamp(min=1e-6)).numpy())
        return cl, np.array(pr), np.concatenate(em).astype(np.float32)

    def reference(self, frame, poly):
        """'Remember this shelf': fingerprints of every product in the zone while it is stocked correctly."""
        H, W = frame.shape[:2]; boxes, _ = self.products(frame); P = poly_px(poly, W, H)
        idx = [i for i in range(len(boxes)) if cv2.pointPolygonTest(P, (float((boxes[i, 0] + boxes[i, 2]) / 2), float((boxes[i, 1] + boxes[i, 3]) / 2)), False) >= 0]
        return self.classify(frame, boxes[idx])[2]

    def _ref(self, z):
        r = z.get("reference")
        if r is None: return None
        if isinstance(r, str) and r == "first_frame": return None
        if isinstance(r, str):
            if r not in self._refs:
                path = r if os.path.isabs(r) else os.path.join(self.here, r); self._refs[r] = np.load(path) if os.path.exists(path) else None
            return self._refs[r]
        return np.asarray(r, np.float32)

    def analyse(self, frame, zones=None):
        """One full check of a frame. Returns per-zone results (also used by the web UI 'Check this frame' button)."""
        zones = self.zones if zones is None else zones; H, W = frame.shape[:2]
        boxes, dconf = self.products(frame); res = []
        cx, cy = ((boxes[:, 0] + boxes[:, 2]) / 2, (boxes[:, 1] + boxes[:, 3]) / 2) if len(boxes) else ([], [])
        e = 3   # products cut off by the picture edge are not judged (half a product is easy to get wrong)
        for z in zones:
            P = poly_px(z["polygon"], W, H)
            idx = [i for i in range(len(boxes)) if cv2.pointPolygonTest(P, (float(cx[i]), float(cy[i])), False) >= 0
                   and boxes[i, 0] > e and boxes[i, 1] > e and boxes[i, 2] < W - e and boxes[i, 3] < H - e]
            cl, pr, em = self.classify(frame, boxes[idx]); ref = self._ref(z)
            sim = (em @ ref.T).max(1) if ref is not None and len(ref) and len(em) else np.zeros(len(idx))
            allowed = set(z.get("allowed", [])); items = []
            for j, i in enumerate(idx):
                odd = cl[j] not in allowed and pr[j] >= self.min_conf
                known = ref is not None and sim[j] >= self.ref_sim          # looks like something that was on this shelf when it was right
                items.append({"box": boxes[i].tolist(), "cls": cl[j], "p": float(pr[j]), "sim": float(sim[j]), "wrong": bool(allowed) and odd and not known})
            res.append({"zone": z, "poly": P, "items": items, "wrong": [it for it in items if it["wrong"]]})
        return res

    @staticmethod
    def message(r):
        z = r["zone"]; w = r["wrong"]; kinds = collections.Counter(label(it["cls"]) for it in w)
        allowed = " / ".join(label(a) for a in z.get("allowed", []))
        what = ", ".join("%s" % k for k, _ in kinds.most_common())
        return "%s: %s don't belong here (%s in the %s shelf). Go fix it." % (z["name"], plural(len(w), "item"), what, allowed) if len(w) != 1 else \
               "%s: 1 item doesn't belong here (%s in the %s shelf). Go fix it." % (z["name"], what, allowed)

    def suggest(self, frame, poly, share=0.25):
        """'Learn from this shelf': which categories make up the products inside this zone right now."""
        r = self.analyse(frame, [{"name": "?", "polygon": poly, "allowed": []}])[0]
        c = collections.Counter(it["cls"] for it in r["items"] if it["p"] >= 0.5); n = sum(c.values())
        return [k for k, v in c.most_common() if n and v / n >= share], c

    def draw(self, img, res, u):
        for r in res:
            P = r["poly"]; ov = img.copy(); cv2.fillPoly(ov, [P], TEAL); cv2.addWeighted(ov, 0.10, img, 0.90, 0, img)
            cv2.polylines(img, [P], True, RED if r["wrong"] else TEAL, max(2, int(2 * u)))
            for it in r["items"]:
                x0, y0, x1, y1 = map(int, it["box"])
                if it["wrong"]:
                    cv2.rectangle(img, (x0, y0), (x1, y1), RED, max(3, int(4 * u)))
                    lab = "WRONG SHELF: %s" % label(it["cls"])
                    (tw, th), _ = cv2.getTextSize(lab, cv2.FONT_HERSHEY_SIMPLEX, 0.5 * u, max(1, int(u)))
                    ty = y0 - 6 if y0 - th - 12 > 0 else y1 + th + 10
                    cv2.rectangle(img, (x0, ty - th - 8), (x0 + tw + 10, ty + 4), RED, -1)
                    cv2.putText(img, lab, (x0 + 5, ty - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.5 * u, WHITE, max(1, int(u)), cv2.LINE_AA)
                else: cv2.rectangle(img, (x0, y0), (x1, y1), GREEN, 1)
            lab = "%s: %s only" % (r["zone"]["name"], " / ".join(label(a) for a in r["zone"].get("allowed", [])) or "(no rule yet)")
            (tw, th), _ = cv2.getTextSize(lab, cv2.FONT_HERSHEY_SIMPLEX, 0.55 * u, max(1, int(u)))
            # name tag at the bottom-centre of the zone (keeps clear of the status panel and the alert boxes at the top)
            x = int((P[:, 0].min() + P[:, 0].max()) / 2 - tw / 2 - 6); y = int(min(P[:, 1].max(), img.shape[0]) - 10 * u)
            x = max(0, min(x, img.shape[1] - tw - 12)); cv2.rectangle(img, (int(x), int(y - th - 8)), (int(x + tw + 12), int(y + 4)), RED if r["wrong"] else TEAL, -1)
            cv2.putText(img, lab, (int(x + 6), int(y - 2)), cv2.FONT_HERSHEY_SIMPLEX, 0.55 * u, WHITE, max(1, int(u)), cv2.LINE_AA)

    def step(self, frame, t):
        """Called every frame; runs the (slower) check at most every `check_every_seconds`, re-uses the last result in between.
           Returns (results, list of (zone_name, message) that have lasted >= alert_after_seconds)."""
        for z in self.zones:   # "reference": "first_frame" = learn how each shelf looks from the first frame (camera starts on a correct shelf)
            if isinstance(z.get("reference"), str) and z["reference"] == "first_frame": z["reference"] = self.reference(frame, z["polygon"])
        if self.last is None or self.last_t is None or t - self.last_t >= self.every or t < self.last_t:
            self.last = self.analyse(frame); self.last_t = t
            for r in self.last: self.hist[r["zone"]["name"]].append(len(r["wrong"]))
        due = []
        for r in self.last:
            nm = r["zone"]["name"]; n = int(np.median(self.hist[nm])) if self.hist[nm] else 0
            if n >= self.min_items:
                self.since.setdefault(nm, t)
                if t - self.since[nm] >= self.hold and r["wrong"]: due.append((nm, self.message(r), len(r["wrong"])))
            else: self.since.pop(nm, None)
        return self.last, due
