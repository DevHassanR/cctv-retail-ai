"""Open any video source: webcam index, video file, RTSP/HTTP stream, or YouTube (live) URL."""
import subprocess, threading, time, shutil
import cv2

def resolve(source):
    """Return (opencv_source, is_live, label)."""
    s = str(source).strip()
    if s.isdigit():
        return int(s), True, "webcam %s" % s
    if "youtube.com" in s or "youtu.be" in s:
        try:
            import yt_dlp
            with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "format": "best[height<=720]/bv*[height<=720]/best"}) as y:
                info = y.extract_info(s, download=False)
            url = info.get("url") or info["requested_formats"][0]["url"]
            return url, bool(info.get("is_live")), "YouTube: %s" % info.get("title", s)[:60]
        except Exception as e:
            raise RuntimeError("Could not open YouTube link (%s). Is yt-dlp installed and up to date?  pip install -U yt-dlp" % e)
    live = s.lower().startswith(("rtsp://", "rtsps://", "rtmp://", "http://", "https://", "udp://", "tcp://"))
    return s, live, s if not live else "stream " + s.split("@")[-1][:60]

class Source:
    """Frame reader. For live sources a background thread always keeps the NEWEST frame (real time, drops stale ones)."""
    def __init__(self, source, realtime=None):
        self.src, self.live, self.label = resolve(source)
        self.realtime = self.live if realtime is None else realtime
        self.cap = None; self.proc = None; self.frame = None; self.n = 0; self.ok = True; self.fps = 25.0
        self.still = None
        if isinstance(self.src, str) and self.src.lower().endswith((".jpg", ".jpeg", ".png", ".bmp", ".webp")):   # a photo: repeat it like a still camera
            self.still = cv2.imread(self.src)
            if self.still is None: raise RuntimeError("Could not open photo: %s" % source)
            self.live = False; self.realtime = False; self.label = "photo " + self.src.replace("\\", "/").split("/")[-1]; self.fps = 5.0; self.limit = 1 if realtime is False else 10 ** 9
            return
        is_hls = isinstance(self.src, str) and (".m3u8" in self.src or "googlevideo" in self.src or "manifest" in self.src)
        if is_hls and shutil.which("ffmpeg"):
            self._open_ffmpeg()
        else:
            if isinstance(self.src, str) and self.src.lower().startswith("rtsp"):
                import os; os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
            self.cap = cv2.VideoCapture(self.src)
            if not self.cap.isOpened():
                raise RuntimeError("Could not open source: %s" % source)
            f = self.cap.get(cv2.CAP_PROP_FPS); self.fps = f if f and 1 < f < 121 else 25.0
        if self.realtime:
            threading.Thread(target=self._loop, daemon=True).start()
            t0 = time.time()
            while self.frame is None and self.ok and time.time() - t0 < 30: time.sleep(0.02)
            if self.frame is None: raise RuntimeError("No frames from source after 30 s: %s" % source)

    def _open_ffmpeg(self):
        # read HLS (YouTube live) through ffmpeg at native pace -> raw frames, scaled to 1280x720
        self.W, self.H = 1280, 720
        self.proc = subprocess.Popen(["ffmpeg", "-v", "error", "-re", "-i", self.src, "-vf", "scale=%d:%d" % (self.W, self.H), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                                     stdout=subprocess.PIPE, bufsize=10 ** 8)
        self.fps = 30.0

    def _read_raw(self):
        if self.proc is not None:
            import numpy as np
            b = self.proc.stdout.read(self.W * self.H * 3)
            if len(b) < self.W * self.H * 3: return False, None
            return True, np.frombuffer(b, np.uint8).reshape(self.H, self.W, 3).copy()
        return self.cap.read()

    def _loop(self):
        fails = 0; t0 = time.time(); k = 0
        while self.ok:
            if not self.live and self.proc is None:   # video file in real-time mode: play at its own speed
                k += 1; d = t0 + k / self.fps - time.time()
                if d > 0: time.sleep(d)
            ok, f = self._read_raw()
            if ok: self.frame = f; self.n += 1; fails = 0
            else:
                fails += 1
                if fails > 200 or self.proc is not None or not self.live: self.ok = False
                time.sleep(0.02)

    def read(self):
        """Returns (frame_id, frame) or (None, None) at end of stream."""
        if self.still is not None:
            if self.n >= self.limit: return None, None
            if self.n: time.sleep(1 / self.fps)
            self.n += 1; return self.n, self.still.copy()
        if self.realtime:
            last = getattr(self, "_last", -1)
            while self.ok and self.n == last: time.sleep(0.003)
            if self.n == last: return None, None
            self._last = self.n; return self.n, self.frame
        ok, f = self._read_raw()
        if not ok: return None, None
        self.n += 1; return self.n, f

    def close(self):
        self.ok = False
        if self.still is not None: return
        if self.cap is not None: self.cap.release()
        if self.proc is not None: self.proc.kill()
