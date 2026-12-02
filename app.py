#!/usr/bin/env python3
"""CCTV Retail AI - point it at your camera.
   python app.py --source 0                       (webcam)
   python app.py --source shop.mp4                (video file)
   python app.py --source "rtsp://user:pass@192.168.1.64:554/Streaming/Channels/101"
   python app.py --source "https://www.youtube.com/watch?v=..."   (YouTube live)
   python app.py --web                            (simple browser UI)
Free & open source (AGPL-3.0). Made by Hassan - @ok_hassanz"""
import argparse, os, sys, time
from cctv import config

def parse():
    p = argparse.ArgumentParser(description="Empty shelves, misplaced items, checkout line, counter, crowding and after-hours alerts on any camera (CPU is fine).")
    p.add_argument("--source", help="webcam index (0), video file, RTSP/HTTP URL or YouTube URL")
    p.add_argument("--mode", choices=["all", "both", "shelf", "empty", "misplaced", "queue", "people"],
                   help="what to watch: all (default), shelf = empty + misplaced, empty, misplaced, queue = line + people, people")
    p.add_argument("--draw-zone", action="store_true", help="click the checkout queue area on the first frame and save it")
    p.add_argument("--zone", help='zone as fractions "x,y;x,y;x,y;..." (0-1), alternative to clicking')
    p.add_argument("--threshold", type=int, help="alert when more than N people are in the queue zone")
    p.add_argument("--spc", type=float, help="seconds per customer, used to estimate wait")
    p.add_argument("--max-people", type=int, help="'too crowded' alert above N people in view (0 = off)")
    p.add_argument("--closed-hours", help='after-hours alert when anyone is seen, e.g. "22:00-07:00"')
    p.add_argument("--log", help="write alerts to this CSV file, e.g. alerts.csv")
    p.add_argument("--webhook", help="POST each alert as JSON to this URL (off by default)")
    p.add_argument("--telegram-token", help="Telegram bot token (off by default)")
    p.add_argument("--telegram-chat", help="Telegram chat id")
    p.add_argument("--save", help="save annotated video to this .mp4")
    p.add_argument("--snapshot", help="save the latest annotated frame to this .jpg every second")
    p.add_argument("--no-window", action="store_true", help="don't open a video window (servers / headless)")
    p.add_argument("--seconds", type=float, default=0, help="stop after N seconds (0 = run until stopped)")
    p.add_argument("--realtime", choices=["auto", "on", "off"], default="auto", help="drop old frames to stay real time (auto: on for cameras/streams)")
    p.add_argument("--config", default=config.PATH, help="config file (default config.json)")
    p.add_argument("--web", action="store_true", help="start the browser UI instead")
    return p.parse_args()

def draw_zone(frame, cfg, path):
    import cv2, numpy as np
    pts = []; H, W = frame.shape[:2]; win = "Draw queue zone: left-click corners | right-click undo | ENTER save | C clear | ESC skip"
    def on(ev, x, y, *_):
        if ev == cv2.EVENT_LBUTTONDOWN: pts.append((x, y))
        elif ev == cv2.EVENT_RBUTTONDOWN and pts: pts.pop()
    cv2.namedWindow(win, cv2.WINDOW_NORMAL); k = min(1.0, 1280 / W, 760 / H); cv2.resizeWindow(win, int(W * k), int(H * k)); cv2.setMouseCallback(win, on)
    while True:
        im = frame.copy()
        if len(pts) >= 2: cv2.polylines(im, [np.array(pts, np.int32)], len(pts) > 2, (235, 160, 40), 2)
        for p in pts: cv2.circle(im, p, 6, (0, 170, 255), -1)
        cv2.putText(im, "Click the corners of the checkout queue area, then press ENTER", (15, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.imshow(win, im); k = cv2.waitKey(30) & 0xFF
        if k in (13, 10) and len(pts) >= 3: break
        if k in (ord("c"), ord("C")): pts.clear()
        if k == 27: cv2.destroyWindow(win); return
    cv2.destroyWindow(win)
    cfg["queue"]["zone"] = [[round(x / W, 4), round(y / H, 4)] for x, y in pts]; config.save(cfg, path)
    print("Saved queue zone (%d points) to %s" % (len(pts), path))

def main():
    a = parse()
    if a.web:
        import webui; webui.main(); return
    if not a.source:
        print("Tell me which camera: python app.py --source 0   (or a video file / RTSP / YouTube URL). Or: python app.py --web"); sys.exit(1)
    cfg = config.load(a.config)
    if a.mode: cfg["mode"] = a.mode; cfg["features"] = {}   # --mode wins over the on/off ticks saved by the web UI
    if a.threshold is not None: cfg["queue"]["alert_threshold"] = a.threshold
    if a.spc is not None: cfg["queue"]["seconds_per_customer"] = a.spc
    if a.max_people is not None: cfg["people"]["max_people"] = a.max_people
    if a.closed_hours is not None: cfg["people"]["closed_hours"] = a.closed_hours
    if a.log: cfg["alerts"]["csv_log"] = a.log
    if a.webhook: cfg["alerts"]["webhook_url"] = a.webhook
    if a.telegram_token: cfg["alerts"]["telegram_bot_token"] = a.telegram_token
    if a.telegram_chat: cfg["alerts"]["telegram_chat_id"] = a.telegram_chat
    if a.zone:
        cfg["queue"]["zone"] = [[float(v) for v in p.split(",")] for p in a.zone.split(";")]; config.save(cfg, a.config)
    if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and not a.no_window:
        print("No screen found - running without a video window (use --save / --snapshot, or the web UI: python app.py --web).")
        a.no_window = True
    import cv2
    from cctv.sources import Source
    from cctv.engine import Engine
    rt = None if a.realtime == "auto" else a.realtime == "on"
    print("Opening", a.source, "..."); src = Source(a.source, realtime=rt); print("Connected:", src.label, "| real-time:", src.realtime)
    _, first = src.read()
    if first is None: print("No video frames."); sys.exit(1)
    if cfg["mode"] in ("queue", "both", "all") and cfg.get("features", {}).get("queue", True) and (a.draw_zone or not cfg["queue"]["zone"]):
        if a.no_window: print("No queue zone set and no window to draw it in - use --zone or the web UI (python app.py --web). Counting the whole frame for now.")
        else:
            try: draw_zone(first, cfg, a.config)
            except cv2.error: print("Could not open a window to draw on - use --zone or the web UI. Counting the whole frame for now.")
    print("Loading AI models (CPU is fine)..."); eng = Engine(cfg)
    writer = None; t_start = time.time(); last_snap = 0; frame = first; n = 0
    print("Running. Press Q in the video window (or Ctrl+C) to stop.")
    try:
        while frame is not None:
            out, st = eng.process(frame, None if src.realtime else n / src.fps); n += 1
            if a.save:
                if writer is None:   # live: fixed 15 fps, each frame held for its real duration, so the saved clip plays in real time
                    writer = cv2.VideoWriter(a.save, cv2.VideoWriter_fourcc(*"mp4v"), 15.0 if src.realtime else src.fps, (out.shape[1], out.shape[0])); wrote = 0; t_rec = time.time()
                if src.realtime:
                    due = max(wrote + 1, int((time.time() - t_rec) * 15))
                    while wrote < due: writer.write(out); wrote += 1
                else: writer.write(out)
            if a.snapshot and time.time() - last_snap > 1: cv2.imwrite(a.snapshot, out); last_snap = time.time()
            if not a.no_window:
                cv2.imshow("CCTV Retail AI  (Q to quit)", out)
                if cv2.waitKey(1) & 0xFF in (ord("q"), 27): break
            if n % 25 == 0: print("frame %d | %s" % (n, {k: v for k, v in st.items() if v is not None}), flush=True)
            if a.seconds and time.time() - t_start > a.seconds: break
            _, frame = src.read()
    except KeyboardInterrupt: pass
    finally:
        src.close()
        if writer: writer.release()
        if not a.no_window: cv2.destroyAllWindows()
    print("Done. %d frames, %d alerts." % (n, len(eng.alerter.history)))

if __name__ == "__main__":
    main()
