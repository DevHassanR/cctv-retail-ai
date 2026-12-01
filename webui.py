"""Simple browser UI (runs on your own computer only): paste a camera link, click the queue zone, press Start.
   python webui.py   ->  open http://127.0.0.1:7860"""
import os, time, threading
import cv2, numpy as np
import gradio as gr
from cctv import config

STOP = threading.Event()
HELP = """### CCTV Retail AI - free, runs 100% on your computer
1. Paste your camera (`0` = webcam, a video file path, `rtsp://...` or a YouTube live link) and press **Get first frame**.
2. **Click the corners** of your checkout queue area on the picture, then **Save zone**. (Skip for shelf-only.)
3. Set your alert limit and press **Start**. Alerts show on the video and in the list below.

Made by **Hassan** - [@ok_hassanz](https://www.instagram.com/ok_hassanz)"""

def rgb(f): return cv2.cvtColor(f, cv2.COLOR_BGR2RGB)

def draw_pts(frame, pts):
    im = frame.copy(); H, W = im.shape[:2]; p = np.array([(int(x * W), int(y * H)) for x, y in pts], np.int32)
    if len(p) >= 2: cv2.polylines(im, [p], len(p) > 2, (235, 160, 40), max(2, W // 500))
    for q in p: cv2.circle(im, tuple(int(v) for v in q), max(5, W // 200), (0, 170, 255), -1)
    return rgb(im)

def grab(source):
    from cctv.sources import Source
    if not str(source).strip(): raise gr.Error("Paste a camera link or file path first.")
    try:
        s = Source(source.strip(), realtime=False); _, f = s.read(); s.close()
    except Exception as e: raise gr.Error(str(e))
    if f is None: raise gr.Error("No picture from that source.")
    pts = config.load()["queue"]["zone"]
    msg = ("Showing your saved zone. Press Clear zone to draw a new one." if pts else "Click the corners of the queue area (at least 3), then Save zone.")
    return f, pts, draw_pts(f, pts), "Got a %dx%d frame. " % (f.shape[1], f.shape[0]) + msg

def click(frame, pts, evt: gr.SelectData):
    if frame is None: return pts, None
    H, W = frame.shape[:2]; x, y = evt.index; pts = (pts or []) + [[round(x / W, 4), round(y / H, 4)]]
    return pts, draw_pts(frame, pts)

def undo(frame, pts):
    pts = (pts or [])[:-1]; return pts, (draw_pts(frame, pts) if frame is not None else None)

def clear(frame):
    return [], (rgb(frame) if frame is not None else None)

def save_zone(pts):
    if pts and len(pts) < 3: raise gr.Error("A zone needs at least 3 corners.")
    cfg = config.load(); cfg["queue"]["zone"] = pts or []; config.save(cfg)
    return "Saved zone with %d corners to config.json" % len(pts or [])

def run(source, mode, threshold, spc, csv_on, webhook, tg_token, tg_chat, pts):
    from cctv.sources import Source
    from cctv.engine import Engine
    STOP.clear(); cfg = config.load()
    cfg["mode"] = mode; cfg["queue"].update(alert_threshold=int(threshold), seconds_per_customer=float(spc))
    if pts and len(pts) >= 3: cfg["queue"]["zone"] = pts
    cfg["alerts"].update(csv_log="alerts.csv" if csv_on else "", webhook_url=webhook.strip(), telegram_bot_token=tg_token.strip(), telegram_chat_id=tg_chat.strip())
    config.save(cfg)
    try: src = Source(source.strip(), realtime=True)   # files play at normal speed, frames dropped if the AI is slower
    except Exception as e: raise gr.Error(str(e))
    yield None, "Loading AI models...", []
    eng = Engine(cfg); t_last = 0
    try:
        while not STOP.is_set():
            _, f = src.read()
            if f is None: break
            out, st = eng.process(f)
            if time.time() - t_last > 0.08:
                t_last = time.time()
                info = " | ".join("%s: %s" % (k, v) for k, v in st.items() if v not in (None, [])) or "running"
                hist = [[h["time"], h["type"], h["message"]] for h in reversed(eng.alerter.history[-50:])]
                yield rgb(out), "**Live:** " + info + "  \nSource: " + src.label, hist
    finally: src.close()
    yield gr.update(), "Stopped. %d alerts this run%s." % (len(eng.alerter.history), " (saved in alerts.csv)" if csv_on else ""), [[h["time"], h["type"], h["message"]] for h in reversed(eng.alerter.history[-50:])]

def stop(): STOP.set(); return "Stopping..."

def build():
    cfg = config.load()
    with gr.Blocks(title="CCTV Retail AI") as ui:
        gr.Markdown(HELP)
        frame, pts = gr.State(None), gr.State(cfg["queue"]["zone"])
        with gr.Row():
            source = gr.Textbox(label="Camera / video", placeholder="0   or   shop.mp4   or   rtsp://user:pass@192.168.1.64:554/Streaming/Channels/101   or   YouTube link", scale=4)
            grab_b = gr.Button("Get first frame", scale=1)
        with gr.Row():
            with gr.Column(scale=3):
                zone_img = gr.Image(label="Click the corners of the checkout queue area", interactive=False, type="numpy")
                with gr.Row():
                    undo_b, clear_b, save_b = gr.Button("Undo point"), gr.Button("Clear zone"), gr.Button("Save zone", variant="secondary")
                status = gr.Markdown("")
            with gr.Column(scale=2):
                mode = gr.Radio(["both", "shelf", "queue"], value=cfg["mode"], label="Detect")
                thr = gr.Slider(1, 30, value=cfg["queue"]["alert_threshold"], step=1, label="Queue alert: more than N people")
                spc = gr.Slider(10, 180, value=cfg["queue"]["seconds_per_customer"], step=5, label="Seconds per customer (for wait estimate)")
                csv_on = gr.Checkbox(value=bool(cfg["alerts"]["csv_log"]), label="Save alerts to alerts.csv")
                with gr.Accordion("Optional: send alerts to a webhook / Telegram (off by default)", open=False):
                    webhook = gr.Textbox(label="Webhook URL (JSON POST)", value=cfg["alerts"]["webhook_url"])
                    tg_token = gr.Textbox(label="Telegram bot token", value=cfg["alerts"]["telegram_bot_token"], type="password")
                    tg_chat = gr.Textbox(label="Telegram chat id", value=cfg["alerts"]["telegram_chat_id"])
                with gr.Row():
                    start_b, stop_b = gr.Button("Start", variant="primary"), gr.Button("Stop", variant="stop")
        live = gr.Image(label="AI view", type="numpy", interactive=False)
        info = gr.Markdown("")
        log = gr.Dataframe(headers=["time", "alert", "details"], label="Alerts", interactive=False)
        grab_b.click(grab, source, [frame, pts, zone_img, status])
        zone_img.select(click, [frame, pts], [pts, zone_img])
        undo_b.click(undo, [frame, pts], [pts, zone_img]); clear_b.click(clear, frame, [pts, zone_img]).then(lambda: [], None, pts)
        save_b.click(save_zone, pts, status)
        start_b.click(run, [source, mode, thr, spc, csv_on, webhook, tg_token, tg_chat, pts], [live, info, log])
        stop_b.click(stop, None, info)
    return ui

def main():
    print("Opening the CCTV Retail AI web UI at http://127.0.0.1:7860  (local only, nothing is uploaded)")
    build().queue().launch(server_name=os.environ.get("HOST", "127.0.0.1"), server_port=int(os.environ.get("PORT", 7860)), inbrowser=not os.environ.get("NO_BROWSER"))

if __name__ == "__main__":
    main()
