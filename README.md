# CCTV Retail AI (free)

Point it at your store camera and it will:

- **Find empty shelves.** It draws a red box on every empty gap, tells you which shelf row it is on, and shows a "SHELF EMPTY - restock" alert.
- **Count the checkout queue.** It counts the people standing in the area you mark, estimates the wait, and shows an "OPEN ANOTHER COUNTER" alert when the line gets too long.

It runs **on your own computer**, and a normal CPU is enough (no graphics card needed). It works with a webcam, a video file, an IP/CCTV camera (RTSP), or a YouTube live link.

![Web UI: empty-shelf alert](docs/ui_shelf.png)

<details><summary>Queue counting screenshot</summary>

![Web UI: checkout queue](docs/ui_queue.png)
</details>

Made by **Hassan** · [@ok_hassanz](https://www.instagram.com/ok_hassanz)

---

## Quick start (3 steps)

1. **Install Python 3.9 or newer** from [python.org](https://www.python.org/downloads/). On Windows, tick "Add python.exe to PATH" during setup.
2. **Download this project** (green "Code" button → Download ZIP) and unzip it.
3. **Double-click `run.bat`** (Windows), or run `./run.sh` (Mac/Linux). The first start takes a few minutes while it installs everything. After that, a page opens in your browser at http://127.0.0.1:7860. Paste your camera, click the queue area, and press **Start**.

**Try it in 10 seconds, no camera needed:** paste `samples/empty_shelves_sample.mp4` into the box, choose **shelf**, and press **Start**. You'll see the empty gaps boxed and the "SHELF EMPTY" alert.

If you're a developer, you can use the command line instead:

```bash
pip install -r requirements.txt
python app.py --source 0          # 0 = your webcam
python app.py --source samples/empty_shelves_sample.mp4 --mode shelf   # try the included sample clip
```

More examples:

```bash
python app.py --source shop.mp4 --mode shelf                    # a video file, shelves only
python app.py --source "rtsp://admin:PASS@192.168.1.64:554/Streaming/Channels/101" --threshold 5 --spc 45
python app.py --source "https://www.youtube.com/watch?v=VIDEO_ID" --mode queue   # YouTube live (needs ffmpeg)
python app.py --source 0 --log alerts.csv --save recording.mp4  # keep an alert log and a recording
python app.py --web                                             # the browser UI
```

| Option | What it does |
|---|---|
| `--source` | `0`/`1` = webcam, a file path, `rtsp://...`, `http://...`, or a YouTube link |
| `--mode` | `shelf`, `queue` or `both` (default `both`) |
| `--threshold N` | queue alert when **more than N** people are in the zone (default 5) |
| `--spc S` | seconds per customer, used for the wait estimate (default 45) |
| `--draw-zone` | draw the queue zone again |
| `--log alerts.csv` | write every alert to a CSV file |
| `--webhook URL` | POST every alert as JSON (off by default) |
| `--telegram-token T --telegram-chat C` | send alerts to Telegram (off by default) |
| `--save out.mp4`, `--snapshot last.jpg` | save the AI view |
| `--no-window`, `--seconds N` | for servers: no window, stop after N seconds |

All settings are saved in `config.json`, and you can edit that file directly. It also holds the alert cooldown (default 60 s between repeat alerts), detection confidence, camera name, and how long a problem must last before it alerts (shelf 3 s, queue 2 s, so one bad frame doesn't trigger an alert).

---

## Connect your CCTV camera (RTSP)

Most IP cameras and NVR/DVR recorders give you an **RTSP link**. Use the camera's username and password, and its IP address on your network. Your computer must be on the **same network** as the camera.

| Brand | Main stream | Smaller, faster sub-stream |
|---|---|---|
| **Hikvision** | `rtsp://USER:PASS@IP:554/Streaming/Channels/101` | `rtsp://USER:PASS@IP:554/Streaming/Channels/102` |
| Hikvision NVR, camera 3 | `rtsp://USER:PASS@IP:554/Streaming/Channels/301` | `.../Streaming/Channels/302` |
| **Dahua** (and many OEMs) | `rtsp://USER:PASS@IP:554/cam/realmonitor?channel=1&subtype=0` | `...channel=1&subtype=1` |
| Dahua NVR, camera 3 | `rtsp://USER:PASS@IP:554/cam/realmonitor?channel=3&subtype=0` | `...channel=3&subtype=1` |
| Other brands | check the manual or search "*brand* RTSP URL" | |

Tips:
- The **sub-stream** (lower resolution) is usually enough and runs faster on a normal PC.
- If your password contains `@`, `#` or `:`, write it encoded (`@` → `%40`, `#` → `%23`, `:` → `%3A`).
- Test the link first in VLC (Media → Open Network Stream). If VLC plays it, this app can too.
- RTSP must be enabled in the camera's settings (on Hikvision it's usually on; on some models you have to turn it on).

## Draw the checkout queue zone

The queue counter only counts people whose **feet** are inside the zone you draw, so people walking past aren't counted.

- **Web UI:** press **Get first frame**, then click the corners of the area where customers stand in line (3 or more clicks, going around the area). Press **Save zone**. Use **Undo point** or **Clear zone** to fix mistakes.
- **Command line:** on the first run (or with `--draw-zone`), a window opens with the first frame. Left-click the corners, right-click to undo, then press **ENTER** to save (**C** clears, **ESC** skips).
- **No screen (server):** pass the corners as fractions of the picture, e.g. `--zone "0.2,0.2;0.6,0.2;0.6,1;0.2,1"`.

The zone is saved in `config.json`, so you only draw it once per camera. If no zone is set, it counts everyone in view.

For cameras looking down from very high up, set `"anchor": "center"` in `config.json` (it then uses the body centre instead of the feet).

## Get alerts on your phone (optional, off by default)

- **Telegram:** create a bot with [@BotFather](https://t.me/BotFather) and copy the token. Send your bot a message, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` to find your chat id. Enter both in the web UI under "Optional", or use `--telegram-token` and `--telegram-chat`.
- **Webhook:** any URL (Zapier, Make, n8n, your own server). Each alert is POSTed as JSON: `{"time", "camera", "type", "message", ...}`.
- **CSV log:** `--log alerts.csv`, or tick "Save alerts to alerts.csv" in the web UI.

---

## How it works (short)

- **Empty shelves:** a small object detector (YOLO11n) that I fine-tuned on **536 real shelf photos** labelled with empty gaps. It looks at every frame, draws boxes around the gaps, and groups them into shelf rows.
- **Queue:** a standard person detector (YOLO11s, pretrained on COCO) plus **ByteTrack** tracking, so each person keeps an ID. It counts the people inside your zone, smooths the count over the last few frames, and times how long each person has waited.
- **Wait estimate:** `people in line × seconds per customer` (you set this number).

## Limitations (please read)

- The shelf model was trained on a **small dataset**: 536 photos (506 train / 19 validation / 11 test). On the 11 held-out test photos it scored **82% mAP50** (precision 0.69, recall 0.78; validation mAP50 0.74). That's a good start, not a guarantee. Expect some missed gaps and some false alarms, especially with lighting, shelf styles, and camera angles that differ from the training photos. More training photos from **your** store would make it a lot more accurate.
- **The queue wait is an estimate**, not a measurement. It's simply people × the seconds-per-customer you set.
- People counting gets less accurate in very crowded scenes, when people block each other, or when people look tiny in the picture (far-away cameras). Use a camera that sees the line clearly.
- Speed on CPU: in my tests on an 8-core CPU, about 15-35 ms per frame for shelves and 30-85 ms for the queue at 1280×720. Slower computers will process fewer frames per second. It always uses the newest frame, so it stays real-time.
- This is a free demo tool, not a certified security product.

## Privacy

Everything runs **locally on your computer**. Video is **not uploaded** anywhere, there is no account and no cloud, and no faces are recognized or stored. The app only sees people as boxes. The only time anything leaves your computer is if **you** turn on the optional webhook or Telegram alert, and then only the short alert text is sent. If you record people, follow your local CCTV and privacy laws and display signage where required.

## Credits

- Shelf training data: **Retail Shelf Void Detection Dataset** by **aminefaris** (Kaggle), licensed **CC BY 4.0**: https://www.kaggle.com/datasets/aminefaris/retail-shelf-void-detection-dataset
- Detection and tracking: **Ultralytics YOLO** (YOLO11), https://github.com/ultralytics/ultralytics (AGPL-3.0), and ByteTrack (via Ultralytics).
- Video input: OpenCV, FFmpeg, yt-dlp. Web UI: Gradio.
- Sample clip `samples/empty_shelves_sample.mp4`: "Supermarket Empty Shelves" by CityXcape on Pexels (https://www.pexels.com/video/supermarket-empty-shelves-3929080/), free to use under the Pexels License (https://www.pexels.com/license/). It's resized, and played forward then backward.
- Footage in the screenshots: Pexels ("Supermarket Empty Shelves" by CityXcape; checkout clip by Kiwi and Camera), Pexels License.

## License

**AGPL-3.0** (see [LICENSE](LICENSE)). This project uses Ultralytics YOLO, which is licensed AGPL-3.0, so this project is AGPL-3.0 too. In plain words: you can use, change and share it for free. If you share a changed version, or run a changed version as an online service, you must publish your source code under the same license. The included model files (`models/shelf_best.pt`, fine-tuned by me, and `models/yolo11s.pt` from Ultralytics) are covered by the same terms. For closed-source commercial use, Ultralytics sells an enterprise license.

Copyright © 2026 Hassan Raza.
