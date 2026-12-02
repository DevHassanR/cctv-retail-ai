"""Simple browser UI (runs on your own computer only).
   python webui.py   ->  open http://127.0.0.1:7860"""
import os, time, threading, collections
import cv2, numpy as np
import gradio as gr
from cctv import config
from cctv.misplaced import CATEGORIES, label

STOP = threading.Event(); LIVE = {"engine": None, "frame": None}; _CHECKER = {}
HELP = """### CCTV Retail AI - runs 100% on your computer
**1. Camera:** paste your camera and press **Get frame**. **2. Shelf rules:** draw each shelf and pick what belongs there.
**3. Live:** press **Start**. Alerts appear on the video, in the list, and in the **Dashboard** tab (with a photo of each one).

Made by **Hassan** · [@ok_hassanz](https://www.instagram.com/ok_hassanz)"""
def cat_choices():
    """The categories your classifier knows (the included one has 5; your own trained one can have any)."""
    try:
        from ultralytics import YOLO
        from cctv.engine import HERE
        names = list(YOLO(os.path.join(HERE, config.load()["misplaced"]["classifier"]), task="classify").names.values())
    except Exception: names = list(CATEGORIES)
    return [(label(k, False), k) for k in names]

def rgb(f): return cv2.cvtColor(f, cv2.COLOR_BGR2RGB)

def draw_pts(frame, pts, zones=(), people_zones=()):
    im = frame.copy(); H, W = im.shape[:2]; th = max(2, W // 500)
    for z in zones:
        p = np.array([(int(x * W), int(y * H)) for x, y in z["polygon"]], np.int32); cv2.polylines(im, [p], True, (180, 160, 0), th)
        cv2.putText(im, "%s: %s" % (z["name"], " / ".join(label(a) for a in z.get("allowed", []))), (int(p[:, 0].min()) + 6, int(p[:, 1].min()) + 28),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8 * W / 1280, (180, 160, 0), max(2, th), cv2.LINE_AA)
    for name, z, col in people_zones:
        if len(z) >= 3:
            p = np.array([(int(x * W), int(y * H)) for x, y in z], np.int32); cv2.polylines(im, [p], True, col, th)
            cv2.putText(im, name, (int(p[:, 0].min()) + 6, int(p[:, 1].min()) + 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8 * W / 1280, col, max(2, th), cv2.LINE_AA)
    p = np.array([(int(x * W), int(y * H)) for x, y in pts], np.int32)
    if len(p) >= 2: cv2.polylines(im, [p], len(p) > 2, (235, 160, 40), th)
    for q in p: cv2.circle(im, tuple(int(v) for v in q), max(5, W // 200), (0, 170, 255), -1)
    return rgb(im)

def people_overlays(cfg):
    return [("Checkout queue", cfg["queue"]["zone"], (235, 160, 40)), ("Staff counter", cfg["people"]["counter_zone"], (60, 200, 255))]

def grab(source):
    from cctv.sources import Source
    if not str(source).strip(): raise gr.Error("Paste a camera link or file path first.")
    try:
        s = Source(source.strip(), realtime=False); _, f = s.read(); s.close()
    except Exception as e: raise gr.Error(str(e))
    if f is None: raise gr.Error("No picture from that source.")
    cfg = config.load()
    return f, [], draw_pts(f, [], people_zones=people_overlays(cfg)), draw_pts(f, [], cfg["misplaced"]["zones"]), \
        "Got a %dx%d frame. Click the corners of an area on the picture." % (f.shape[1], f.shape[0])

def click(frame, pts, evt: gr.SelectData, which="people"):
    if frame is None: raise gr.Error("Press Get frame first.")
    H, W = frame.shape[:2]; x, y = evt.index; pts = (pts or []) + [[round(x / W, 4), round(y / H, 4)]]
    cfg = config.load()
    return pts, (draw_pts(frame, pts, people_zones=people_overlays(cfg)) if which == "people" else draw_pts(frame, pts, cfg["misplaced"]["zones"]))

def click_people(frame, pts, evt: gr.SelectData): return click(frame, pts, evt, "people")
def click_shelf(frame, pts, evt: gr.SelectData): return click(frame, pts, evt, "shelf")

def undo(frame, pts, which):
    pts = (pts or [])[:-1]; cfg = config.load()
    if frame is None: return pts, None
    return pts, (draw_pts(frame, pts, people_zones=people_overlays(cfg)) if which == "people" else draw_pts(frame, pts, cfg["misplaced"]["zones"]))

def save_people_zone(pts, kind, frame):
    if not pts or len(pts) < 3: raise gr.Error("Click at least 3 corners first.")
    cfg = config.load()
    if kind == "Checkout queue area": cfg["queue"]["zone"] = pts
    else: cfg["people"]["counter_zone"] = pts
    config.save(cfg)
    return [], (draw_pts(frame, [], people_zones=people_overlays(cfg)) if frame is not None else None), "Saved the %s (%d corners)." % (kind.lower(), len(pts))

def clear_people_zone(kind, frame):
    cfg = config.load()
    if kind == "Checkout queue area": cfg["queue"]["zone"] = []
    else: cfg["people"]["counter_zone"] = []
    config.save(cfg); return [], (draw_pts(frame, [], people_zones=people_overlays(cfg)) if frame is not None else None), "Cleared the %s." % kind.lower()

def checker():
    if "c" not in _CHECKER:
        from cctv.misplaced import ShelfChecker
        from cctv.engine import HERE
        _CHECKER["c"] = ShelfChecker(config.load(), HERE)
    return _CHECKER["c"]

def zones_table(cfg=None):
    cfg = cfg or config.load()
    return [[z["name"], ", ".join(label(a, False) for a in z.get("allowed", [])), len(z["polygon"])] for z in cfg["misplaced"]["zones"]]

def suggest(frame, pts):
    if frame is None or not pts or len(pts) < 3: raise gr.Error("Get a frame and click the corners of the shelf first.")
    cats, counts = checker().suggest(frame, pts)
    n = sum(counts.values())
    if not n: return gr.update(), "No products found inside that area."
    txt = ", ".join("%s %d%%" % (label(k), round(100 * v / n)) for k, v in counts.most_common())
    return gr.update(value=cats), "Found %d products in this area: %s. I ticked the main ones; change them if needed." % (n, txt)

def remember(frame, z):
    """Save fingerprints of the products in this zone as they look right now (when the shelf is stocked correctly)."""
    import numpy as np
    from cctv.engine import HERE
    os.makedirs(os.path.join(HERE, "references"), exist_ok=True)
    fn = os.path.join("references", "".join(c if c.isalnum() else "_" for c in z["name"]) + ".npy")
    e = checker().reference(frame, z["polygon"]); np.save(os.path.join(HERE, fn), e); z["reference"] = fn
    return len(e)

def add_zone(frame, pts, name, allowed, ref_on=True):
    if not pts or len(pts) < 3: raise gr.Error("Click at least 3 corners of the shelf first.")
    if not allowed: raise gr.Error("Pick what belongs on this shelf.")
    cfg = config.load(); zs = cfg["misplaced"]["zones"]; name = (name or "").strip() or "Shelf %d" % (len(zs) + 1)
    z = {"name": name, "polygon": pts, "allowed": list(allowed)}; extra = ""
    if ref_on and frame is not None: extra = " Remembered %d products as they look now." % remember(frame, z)
    zs[:] = [x for x in zs if x["name"] != name] + [z]; config.save(cfg); _CHECKER.clear()
    return [], (draw_pts(frame, [], zs) if frame is not None else None), zones_table(cfg), gr.update(choices=[z["name"] for z in zs]), "Saved **%s**: %s only.%s" % (name, ", ".join(label(a) for a in allowed), extra), "Shelf %d" % (len(zs) + 1)

def del_zone(frame, name):
    cfg = config.load(); zs = cfg["misplaced"]["zones"]; zs[:] = [z for z in zs if z["name"] != name]; config.save(cfg); _CHECKER.clear()
    return (draw_pts(frame, [], zs) if frame is not None else None), zones_table(cfg), gr.update(choices=[z["name"] for z in zs], value=None)

def load_demo_rules(frame):
    """For samples/misplaced_demo.mp4: Shelf 1 = drinks, Shelf 2 = cosmetics & cleaning."""
    import json
    from cctv.engine import HERE
    demo = json.load(open(os.path.join(HERE, "samples", "misplaced_demo_config.json"), encoding="utf-8"))
    cfg = config.load(); cfg["misplaced"]["zones"] = demo["misplaced"]["zones"]; zs = cfg["misplaced"]["zones"]
    if frame is not None:
        for z in zs: remember(frame, z)      # the first frame of the sample is the correctly-stocked shelf
    config.save(cfg); _CHECKER.clear()
    return (draw_pts(frame, [], zs) if frame is not None else None), zones_table(cfg), gr.update(choices=[z["name"] for z in zs]), \
        "Loaded the sample's rules: **Shelf 1** drinks only, **Shelf 2** cosmetics & cleaning only. Now open the **Live** tab and press Start."

def test_frame(frame):
    if frame is None: raise gr.Error("Press Get frame first.")
    cfg = config.load()
    if not cfg["misplaced"]["zones"]: raise gr.Error("Add at least one shelf zone first.")
    c = checker(); t = time.time(); res = c.analyse(frame); ms = (time.time() - t) * 1000
    img = frame.copy(); c.draw(img, res, max(0.6, img.shape[1] / 1280))
    lines = [("**%s**" % c.message(r)) if r["wrong"] else "%s: all %d items OK." % (r["zone"]["name"], len(r["items"])) for r in res]
    return rgb(img), "  \n".join(lines) + "  \n_(checked in %.0f ms)_" % ms

def run(source, thr, spc, max_people, closed, unattended, csv_on, webhook, tg_token, tg_chat, f_empty, f_mis, f_queue, f_people):
    from cctv.sources import Source
    from cctv.engine import Engine
    STOP.clear(); cfg = config.load(); cfg["mode"] = "all"
    cfg["features"] = {"empty_shelf": f_empty, "misplaced": f_mis, "queue": f_queue, "people": f_people}
    cfg["queue"].update(alert_threshold=int(thr), seconds_per_customer=float(spc))
    cfg["people"].update(max_people=int(max_people), closed_hours=closed.strip(), unattended_after_seconds=float(unattended))
    cfg["alerts"].update(csv_log="alerts.csv" if csv_on else "", webhook_url=webhook.strip(), telegram_bot_token=tg_token.strip(), telegram_chat_id=tg_chat.strip())
    config.save(cfg)
    try: src = Source(source.strip(), realtime=True)   # files play at normal speed, frames dropped if the AI is slower
    except Exception as e: raise gr.Error(str(e))
    yield None, "Loading AI models...", []
    eng = Engine(cfg); LIVE["engine"] = eng; t_last = 0
    try:
        while not STOP.is_set():
            _, f = src.read()
            if f is None: break
            LIVE["frame"] = f; out, st = eng.process(f)
            if time.time() - t_last > 0.08:
                t_last = time.time()
                info = " | ".join("%s: %s" % (k, v) for k, v in st.items() if v not in (None, [])) or "running"
                yield rgb(out), "**Live:** " + info + "  \nSource: " + src.label, log_rows(eng)
    finally: src.close()
    yield gr.update(), "Stopped. %d alerts this run%s." % (len(eng.alerter.history), " (saved in alerts.csv)" if csv_on else ""), log_rows(eng)

def log_rows(eng): return [[h["time"].replace("T", " "), h["type"].split(":")[0].replace("_", " "), h["message"]] for h in reversed(eng.alerter.history[-200:])]

def stop(): STOP.set(); return "Stopping..."

def dashboard():
    eng = LIVE["engine"]
    if eng is None: return [], [], None, [], "Start the camera in the **Live** tab first."
    h = eng.alerter.history; c = collections.Counter(x["type"].split(":")[0] for x in h)
    names = {"misplaced": "Wrong item on a shelf", "shelf_empty": "Empty shelf", "queue_long": "Long checkout line", "counter_unattended": "Counter unattended",
             "after_hours": "Person after hours", "too_crowded": "Too crowded"}
    summary = [[names.get(k, k), v, next(x["time"].replace("T", " ") for x in reversed(h) if x["type"].startswith(k))] for k, v in c.most_common()]
    pics = [(x["snapshot"], "%s - %s" % (x["time"][11:], x["message"])) for x in reversed(h[-24:]) if x.get("snapshot") and os.path.exists(x["snapshot"])]
    heat = rgb(eng.people.heatmap(LIVE["frame"])) if eng.people is not None and LIVE["frame"] is not None else None
    peak = "Most people seen at once: **%d**." % eng.people.peak if eng.people is not None else ""
    return summary, log_rows(eng), heat, pics, "%d alerts this run. %s" % (len(h), peak)

def build():
    cfg = config.load()
    with gr.Blocks(title="CCTV Retail AI") as ui:
        gr.Markdown(HELP)
        frame, ppts, spts = gr.State(None), gr.State([]), gr.State([])
        with gr.Row():
            source = gr.Textbox(label="Camera / video / photo", placeholder="0   or   shop.mp4   or   rtsp://user:pass@192.168.1.64:554/Streaming/Channels/101   or   YouTube link", scale=4)
            grab_b = gr.Button("Get frame", scale=1)
        status = gr.Markdown("")
        with gr.Tabs():
            with gr.Tab("Shelf rules (misplaced items)"):
                gr.Markdown("Click the corners of one shelf (or one section), say what belongs there, and press **Save shelf**. Repeat for each shelf. "
                            "Tip: point the camera at a correctly stocked shelf and press **Suggest from this shelf**.")
                with gr.Row():
                    with gr.Column(scale=3):
                        shelf_img = gr.Image(label="Click the corners of the shelf", interactive=False, type="numpy")
                        with gr.Row(): s_undo, s_clear = gr.Button("Undo point"), gr.Button("Clear points")
                    with gr.Column(scale=2):
                        zname = gr.Textbox(label="Shelf name", value="Shelf %d" % (len(cfg["misplaced"]["zones"]) + 1))
                        allowed = gr.CheckboxGroup(cat_choices(), label="What belongs on this shelf")
                        ref_on = gr.Checkbox(True, label="Also remember how this shelf looks now (fewer false alarms; do it while the shelf is stocked correctly)")
                        with gr.Row(): sug_b, add_b = gr.Button("Suggest from this shelf"), gr.Button("Save shelf", variant="primary")
                        zmsg = gr.Markdown("")
                        ztab = gr.Dataframe(headers=["shelf", "allowed", "corners"], value=zones_table(cfg), label="Your shelves", interactive=False)
                        with gr.Row():
                            zdel = gr.Dropdown([z["name"] for z in cfg["misplaced"]["zones"]], label="Delete a shelf"); zdel_b = gr.Button("Delete")
                        with gr.Row():
                            test_b = gr.Button("Check this frame now"); demo_b = gr.Button("Load the sample's shelf rules")
                test_img = gr.Image(label="Check result", type="numpy", interactive=False); test_txt = gr.Markdown("")
            with gr.Tab("Checkout & people"):
                with gr.Row():
                    with gr.Column(scale=3):
                        ppl_img = gr.Image(label="Click the corners of the area", interactive=False, type="numpy")
                        with gr.Row(): p_undo, p_clear = gr.Button("Undo point"), gr.Button("Clear this area")
                    with gr.Column(scale=2):
                        pkind = gr.Radio(["Checkout queue area", "Staff counter area"], value="Checkout queue area", label="Which area are you drawing?")
                        p_save = gr.Button("Save area", variant="primary"); pmsg = gr.Markdown("")
                        thr = gr.Slider(1, 30, value=cfg["queue"]["alert_threshold"], step=1, label="Long line alert: more than N people")
                        spc = gr.Slider(10, 180, value=cfg["queue"]["seconds_per_customer"], step=5, label="Seconds per customer (for wait estimate)")
                        unatt = gr.Slider(10, 300, value=cfg["people"]["unattended_after_seconds"], step=5, label="Counter unattended alert after N seconds (while customers wait)")
                        maxp = gr.Number(value=cfg["people"]["max_people"], precision=0, label="Too-crowded alert above N people in view (0 = off)")
                        closed = gr.Textbox(value=cfg["people"]["closed_hours"], label="Closed hours for after-hours alerts, e.g. 22:00-07:00 (empty = off)")
            with gr.Tab("Live"):
                with gr.Row():
                    f_empty = gr.Checkbox(True, label="Empty shelves"); f_mis = gr.Checkbox(True, label="Misplaced items")
                    f_queue = gr.Checkbox(True, label="Checkout line"); f_people = gr.Checkbox(True, label="People: counter, crowding, after hours")
                with gr.Row():
                    csv_on = gr.Checkbox(value=bool(cfg["alerts"]["csv_log"]), label="Save alerts to alerts.csv")
                with gr.Accordion("Optional: send alerts to a webhook / Telegram (off by default)", open=False):
                    webhook = gr.Textbox(label="Webhook URL (JSON POST)", value=cfg["alerts"]["webhook_url"])
                    tg_token = gr.Textbox(label="Telegram bot token", value=cfg["alerts"]["telegram_bot_token"], type="password")
                    tg_chat = gr.Textbox(label="Telegram chat id", value=cfg["alerts"]["telegram_chat_id"])
                with gr.Row(): start_b, stop_b = gr.Button("Start", variant="primary"), gr.Button("Stop", variant="stop")
                live = gr.Image(label="AI view", type="numpy", interactive=False); info = gr.Markdown("")
                log = gr.Dataframe(headers=["time", "alert", "what to do"], label="Alerts", interactive=False, wrap=True)
            with gr.Tab("Dashboard"):
                dash_b = gr.Button("Refresh"); dmsg = gr.Markdown("Start the camera in the **Live** tab, then press Refresh.")
                with gr.Row():
                    dsum = gr.Dataframe(headers=["alert", "count", "last seen"], label="Today's alerts", interactive=False)
                    dheat = gr.Image(label="Busiest areas (where people stood most)", type="numpy", interactive=False)
                dpics = gr.Gallery(label="Photo of each alert", columns=4, height=420)
                dlog = gr.Dataframe(headers=["time", "alert", "what to do"], label="Alert log", interactive=False, wrap=True)
        grab_b.click(grab, source, [frame, ppts, ppl_img, shelf_img, status]).then(lambda: [], None, spts)
        shelf_img.select(click_shelf, [frame, spts], [spts, shelf_img]); ppl_img.select(click_people, [frame, ppts], [ppts, ppl_img])
        s_undo.click(lambda f, p: undo(f, p, "shelf"), [frame, spts], [spts, shelf_img]); p_undo.click(lambda f, p: undo(f, p, "people"), [frame, ppts], [ppts, ppl_img])
        s_clear.click(lambda f: ([], draw_pts(f, [], config.load()["misplaced"]["zones"]) if f is not None else None), frame, [spts, shelf_img])
        sug_b.click(suggest, [frame, spts], [allowed, zmsg])
        add_b.click(add_zone, [frame, spts, zname, allowed, ref_on], [spts, shelf_img, ztab, zdel, zmsg, zname])
        zdel_b.click(del_zone, [frame, zdel], [shelf_img, ztab, zdel])
        test_b.click(test_frame, frame, [test_img, test_txt])
        demo_b.click(load_demo_rules, frame, [shelf_img, ztab, zdel, zmsg])
        p_save.click(save_people_zone, [ppts, pkind, frame], [ppts, ppl_img, pmsg]); p_clear.click(clear_people_zone, [pkind, frame], [ppts, ppl_img, pmsg])
        start_b.click(run, [source, thr, spc, maxp, closed, unatt, csv_on, webhook, tg_token, tg_chat, f_empty, f_mis, f_queue, f_people], [live, info, log])
        stop_b.click(stop, None, info)
        dash_b.click(dashboard, None, [dsum, dlog, dheat, dpics, dmsg])
    return ui

def main():
    port = int(os.environ.get("PORT", 7860))
    print("Opening the CCTV Retail AI web UI at http://127.0.0.1:%d  (local only, nothing is uploaded)" % port)
    build().queue().launch(server_name=os.environ.get("HOST", "127.0.0.1"), server_port=port, inbrowser=not os.environ.get("NO_BROWSER"), allowed_paths=[os.path.abspath("alerts")])

if __name__ == "__main__":
    main()
