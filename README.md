# CCTV Retail AI (free)

Point it at your store camera and it watches for the everyday problems that cost a supermarket money:

| Problem in the store | What the app does | Alert you get |
|---|---|---|
| **Empty shelves** (lost sales) | finds empty gaps and says which shelf row | `SHELF EMPTY - restock` |
| **Items on the wrong shelf** (customers can't find them, wrong prices at the till) | you say what belongs on each shelf; it recognises every product and flags the ones that don't belong | `FIX SHELF 1 - 1 cosmetics item on the drinks shelf` |
| **Long checkout line** (people walk out) | counts people in the line and estimates the wait | `OPEN ANOTHER COUNTER` |
| **Nobody at the counter** while customers wait | watches the staff side of the till | `CHECKOUT COUNTER UNATTENDED` |
| **Too crowded** | counts everyone in view | `TOO CROWDED` |
| **Someone inside after closing** | any person seen during your closed hours | `PERSON AFTER HOURS` |
| **Where customers go** | a heatmap of where people stand the most | (dashboard) |

Every alert shows on screen, goes into the alert log with a **snapshot photo**, and can be sent to your phone (Telegram) or any webhook.

It runs **on your own computer**, and a normal CPU is enough (no graphics card needed). It works with a webcam, a video file, a photo, an IP/CCTV camera (RTSP), or a YouTube live link.

![Misplaced item alert](docs/ui_misplaced.png)

<details><summary>More screenshots: empty shelves, checkout line, dashboard</summary>

![Web UI: empty-shelf alert](docs/ui_shelf.png)
![Web UI: checkout queue](docs/ui_queue.png)
![Dashboard](docs/ui_dashboard.png)
</details>

Made by **Hassan** · [@ok_hassanz](https://www.instagram.com/ok_hassanz)

---

## Quick start (3 steps)

1. **Install Python 3.9 or newer** from [python.org](https://www.python.org/downloads/). On Windows, tick "Add python.exe to PATH" during setup.
2. **Download this project** (green "Code" button → Download ZIP) and unzip it.
3. **Double-click `run.bat`** (Windows), or run `./run.sh` (Mac/Linux). The first start takes a few minutes while it installs everything. After that, a page opens in your browser at http://127.0.0.1:7860. Paste your camera, press **Get frame**, set up your shelves and checkout in the tabs, and press **Start** in the **Live** tab.

**Try it without a camera:**
- **Misplaced items:** paste `samples/misplaced_demo.mp4`, press **Get frame**, open **Shelf rules** and press **Load the sample's shelf rules**, then go to **Live** and press **Start**. After a few seconds a shampoo bottle appears on the drinks shelf and a juice carton on the shampoo shelf, and you get a "FIX SHELF" alert for each.
- **Empty shelves:** paste `samples/empty_shelves_sample.mp4`, untick everything except **Empty shelves** in the **Live** tab, and press **Start**.

If you're a developer, you can use the command line instead:

```bash
pip install -r requirements.txt
python app.py --source 0          # 0 = your webcam
python app.py --source samples/empty_shelves_sample.mp4 --mode empty   # try the included sample clip
python app.py --source samples/misplaced_demo.mp4 --config samples/misplaced_demo_config.json   # misplaced-item demo
```

More examples:

```bash
python app.py --source shop.mp4 --mode shelf                    # a video file, shelves only (empty + misplaced)
python app.py --source 0 --max-people 40 --closed-hours "22:00-07:00"   # crowding and after-hours alerts
python app.py --source "rtsp://admin:PASS@192.168.1.64:554/Streaming/Channels/101" --threshold 5 --spc 45
python app.py --source "https://www.youtube.com/watch?v=VIDEO_ID" --mode queue   # YouTube live (needs ffmpeg)
python app.py --source 0 --log alerts.csv --save recording.mp4  # keep an alert log and a recording
python app.py --web                                             # the browser UI
```

| Option | What it does |
|---|---|
| `--source` | `0`/`1` = webcam, a file path, `rtsp://...`, `http://...`, or a YouTube link |
| `--mode` | `all` (default), `shelf` (empty + misplaced), `empty`, `misplaced`, `queue` (line + people), `people` |
| `--threshold N` | queue alert when **more than N** people are in the zone (default 5) |
| `--spc S` | seconds per customer, used for the wait estimate (default 45) |
| `--max-people N` | "too crowded" alert above N people in view (0 = off) |
| `--closed-hours "22:00-07:00"` | after-hours alert if anyone is seen in this time |
| `--draw-zone` | draw the queue zone again |
| `--log alerts.csv` | write every alert to a CSV file |
| `--webhook URL` | POST every alert as JSON (off by default) |
| `--telegram-token T --telegram-chat C` | send alerts to Telegram (off by default) |
| `--save out.mp4`, `--snapshot last.jpg` | save the AI view |
| `--no-window`, `--seconds N` | for servers: no window, stop after N seconds |

All settings are saved in `config.json`, and you can edit that file directly. It also holds the alert cooldown (default 60 s between repeat alerts), detection confidence, camera name, and how long a problem must last before it alerts (empty shelf 3 s, misplaced item 5 s, queue 2 s, unattended counter 30 s), so one bad frame doesn't trigger an alert. Alert snapshots are saved in the `alerts/` folder.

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

## Set up shelf rules (misplaced items)

In the web UI, open the **Shelf rules** tab:

1. Press **Get frame** (with the camera pointing at your shelves).
2. Click the corners of one shelf or one section of a shelf (3 or more clicks).
3. Tick **what belongs on this shelf**: drinks, coffee & tea, food, cosmetics & cleaning, medicine. Not sure? Press **Suggest from this shelf** and it ticks what it sees there now.
4. Leave **"Also remember how this shelf looks now"** ticked if the shelf is stocked correctly at this moment. It stores a small "fingerprint" of each product on it, and anything that looks like one of those products is never flagged. This removes most false alarms from products the model doesn't know well.
5. Press **Save shelf**. Repeat for each shelf, then press **Check this frame now** to test.

An alert fires when a wrong item stays on a shelf for **5 seconds** (so a customer holding a bottle in front of a shelf doesn't trigger it). Rules are saved in `config.json` under `misplaced.zones`. Without the web UI you can write them yourself: corners are fractions of the picture (0-1), and `"reference": "first_frame"` remembers each shelf from the first frame the camera sees.

```json
"zones": [{"name": "Drinks aisle", "polygon": [[0.0, 0.05], [0.5, 0.05], [0.5, 0.98], [0.0, 0.98]], "allowed": ["drinks", "coffee_tea"], "reference": "first_frame"}]
```

## Checkout counter, crowding and after-hours

In the **Checkout & people** tab:
- **Checkout queue:** click the area where customers stand in line (see below).
- **Staff counter:** choose "Staff counter area" and click the area behind the till where the cashier stands. If nobody is there for 30 seconds (you can change it) **while customers are waiting**, you get `CHECKOUT COUNTER UNATTENDED`.
- **Too crowded:** set the maximum number of people in view (0 = off).
- **Closed hours:** e.g. `22:00-07:00`. Anyone seen in that time for 2 seconds gives a `PERSON AFTER HOURS` alert with a snapshot.

The **Dashboard** tab shows all alerts by type, the alert log, the snapshots, and a heatmap of where people spent the most time.

## Draw the checkout queue zone

The queue counter only counts people whose **feet** are inside the zone you draw, so people walking past aren't counted.

- **Web UI:** press **Get frame**, open **Checkout & people**, then click the corners of the area where customers stand in line (3 or more clicks, going around the area). Press **Save area**. Use **Undo point** or **Clear this area** to fix mistakes.
- **Command line:** on the first run (or with `--draw-zone`), a window opens with the first frame. Left-click the corners, right-click to undo, then press **ENTER** to save (**C** clears, **ESC** skips).
- **No screen (server):** pass the corners as fractions of the picture, e.g. `--zone "0.2,0.2;0.6,0.2;0.6,1;0.2,1"`.

The zone is saved in `config.json`, so you only draw it once per camera. If no zone is set, it counts everyone in view.

For cameras looking down from very high up, set `"anchor": "center"` in `config.json` (it then uses the body centre instead of the feet).

## Get alerts on your phone (optional, off by default)

- **Telegram:** create a bot with [@BotFather](https://t.me/BotFather) and copy the token. Send your bot a message, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` to find your chat id. Enter both in the web UI under "Optional", or use `--telegram-token` and `--telegram-chat`.
- **Webhook:** any URL (Zapier, Make, n8n, your own server). Each alert is POSTed as JSON: `{"time", "camera", "type", "message", ...}`.
- **CSV log:** `--log alerts.csv`, or tick "Save alerts to alerts.csv" in the web UI.

---

## Train it on your own shelves

The included models are a good start. Trained on photos from **your** store, they get a lot better. A normal computer works (slow, a few hours); a computer with an NVIDIA graphics card is much faster (add `--device 0`).

**A) Your own product categories (for misplaced items):**

1. Take **50-100 photos of your shelves** with your phone or grab them from your CCTV: different shelves, times of day and lighting.
2. Cut out every product automatically:
   ```bash
   python tools/crop_products.py --photos my_shelf_photos --out my_crops
   ```
3. Make one folder per category and drag the cut-outs into them, for example `my_categories/train/drinks`, `my_categories/train/baby_food`, `my_categories/train/pet_food`. Aim for **at least 100 cut-outs per category**. Move about 1 in 5 into `my_categories/val/<same name>` so the training can test itself.
4. Train:
   ```bash
   python tools/train.py categories --data my_categories
   ```
   When it finishes, the new model is copied into `models/` and `config.json` is switched to it. Your folder names become the choices in the **Shelf rules** tab.

**B) Better empty-gap or product finding:**

1. Label your photos with boxes in a free tool like [Label Studio](https://labelstud.io) or [CVAT](https://www.cvat.ai): one class, `gap` (empty space) or `product`. Export in **YOLO** format.
2. Make a `data.yaml` that points to your `train` and `val` image folders, with `names: ['gap']` or `names: ['product']`.
3. Train, starting from the included model:
   ```bash
   python tools/train.py gaps     --data my_gaps/data.yaml
   python tools/train.py products --data my_products/data.yaml
   ```
4. Restart the app. It uses the new model automatically. Check the printed **mAP50** (higher is better) before and after.

Tip: 200 well-labelled photos from your own store usually beat 2,000 photos from somewhere else.

---

## How it works (short)

- **Empty shelves:** a small object detector (YOLO11n) that I fine-tuned on **536 real shelf photos** labelled with empty gaps. It looks at every frame, draws boxes around the gaps, and groups them into shelf rows.
- **Misplaced items:** two small models work together, about once per second:
  1. A **product detector** (YOLO11n, fine-tuned on 1,120 real supermarket shelf photos) finds every single product on the shelf.
  2. A **category classifier** (YOLO11n-cls, trained on 32,595 product cut-outs) looks at each product and says what kind it is: drinks, coffee & tea, food, cosmetics & cleaning, or medicine.
  3. The app compares that with **your rule** for the shelf ("drinks only"). Anything else that stays there for 5 seconds gives you `Shelf 3: 2 items don't belong here. Go fix it.`
  4. Optional **shelf memory**: while the shelf is stocked correctly it saves a fingerprint of each product, and products that look like those are never flagged. This stops false alarms on products the model doesn't know well.
- **Queue:** a standard person detector (YOLO11s, pretrained on COCO) plus **ByteTrack** tracking, so each person keeps an ID. It counts the people inside your zone, smooths the count over the last few frames, and times how long each person has waited.
- **Wait estimate:** `people in line × seconds per customer` (you set this number).
- **Counter unattended / crowding / after hours / heatmap:** the same person detector. It checks whether anyone stands in the staff area behind the till, counts everyone in view, checks the clock against your closed hours, and adds up where people's feet were to draw the heatmap.

### Test results (real numbers, on photos the models were not trained on)

| Model | Test | Result |
|---|---|---|
| Product detector | 240 validation shelf photos (not used for training), 19,263 products | **92.1% mAP50** (precision 0.89, recall 0.86) |
| Category classifier | 6,373 products from held-out photos | **95.3%** correct (97.2% when it is at least 70% sure, which is 96% of products) |
| Category classifier | 950 products it **never saw at all** (products left out of training on purpose) | **92.5%** correct |
| Wrong-shelf alert, rule only | 209 held-out shelf photos, 2 products of another category swapped into each | found 304 of 457 wrong items (67%), but **4 false flags per 100 products**: too noisy on its own |
| Wrong-shelf alert, rule + **shelf memory** (on by default in the web UI) | the same 209 photos | found **276 of the 418 swapped-in items (66%)**; **96.5%** of its flags were right; 0.07 false flags per 100 products (9 of 209 photos had one) |

How the wrong-shelf test works: I took 209 held-out shelf photos where one category fills the shelf (14,819 products), set the rule to that category, and swapped 2 products in each photo for products of another category, cut from other held-out photos. Then I checked whether the app flags exactly those. The 457 wrong items include 39 odd products that were really on those shelves already. Shelf memory accepts those on purpose, because it remembers the shelf exactly as it was when you saved it. Shelf memory was saved from the same photo before the swap, like a fixed CCTV camera.

In plain words: with shelf memory on, it catches about 2 out of 3 wrong items, and it almost never cries wolf. Food items swapped in were caught least often (67 of 129); cosmetics and medicine most often (67 of 98, 51 of 73).

## Limitations (please read)

- The shelf model was trained on a **small dataset**: 536 photos (506 train / 19 validation / 11 test). On the 11 held-out test photos it scored **82% mAP50** (precision 0.69, recall 0.78; validation mAP50 0.74). That's a good start, not a guarantee. Expect some missed gaps and some false alarms, especially with lighting, shelf styles, and camera angles that differ from the training photos. More training photos from **your** store would make it a lot more accurate.
- **Misplaced items** works by product *category* (drinks, coffee & tea, food, cosmetics & cleaning, medicine), not by exact product. It can tell "shampoo on the juice shelf", but not "Pepsi in the Coke slot". To check your own categories (for example "baby food" vs "pet food"), train it on your shelves (see below).
- The category model was trained on photos from European (Polish) supermarkets. Products, packaging and lighting in your store may look different, so expect some false alarms until you turn on **shelf memory** or train on your own photos. Products the model is unsure about (below 70%) are never flagged.
- Small, far-away or half-hidden products are harder. Products cut off by the edge of the picture are skipped. Point the camera straight at the shelf, close enough that each product is clearly visible.
- `samples/misplaced_demo.mp4` is a **staged** clip: I made it from real shelf photos and moved real products between them, so you can try the feature without a camera.
- **The queue wait is an estimate**, not a measurement. It's simply people × the seconds-per-customer you set.
- People counting gets less accurate in very crowded scenes, when people block each other, or when people look tiny in the picture (far-away cameras). Use a camera that sees the line clearly.
- Speed on CPU: in my tests on an 8-core CPU, about 15-35 ms per frame for empty shelves and 30-85 ms for the queue at 1280×720. The misplaced-item check takes about 130-180 ms on a 1920×1080 frame and runs once per second. Slower computers will process fewer frames per second. It always uses the newest frame, so it stays real-time.
- This is a free demo tool, not a certified security product.

## Privacy

Everything runs **locally on your computer**. Video is **not uploaded** anywhere, there is no account and no cloud, and no faces are recognized or stored. The app only sees people as boxes. The only time anything leaves your computer is if **you** turn on the optional webhook or Telegram alert, and then only the short alert text is sent. If you record people, follow your local CCTV and privacy laws and display signage where required.

## Credits

- Product and category training data: **SKUs_on_shelves_PL** by **shelfwise-by-form** (Hugging Face), licensed **CC BY 4.0**: https://huggingface.co/datasets/shelfwise-by-form/SKUs_on_shelves_PL. I used a subset of 1,600 photos (1,120 train / 240 validation / 240 test) and grouped the products into 5 shelf categories. `samples/misplaced_demo.mp4` is made from its test photos (changed: cropped, two shelves put side by side, products moved between them).
- Empty-shelf training data: **Retail Shelf Void Detection Dataset** by **aminefaris** (Kaggle), licensed **CC BY 4.0**: https://www.kaggle.com/datasets/aminefaris/retail-shelf-void-detection-dataset
- Detection and tracking: **Ultralytics YOLO** (YOLO11), https://github.com/ultralytics/ultralytics (AGPL-3.0), and ByteTrack (via Ultralytics).
- Video input: OpenCV, FFmpeg, yt-dlp. Web UI: Gradio.
- Sample clip `samples/empty_shelves_sample.mp4`: "Supermarket Empty Shelves" by CityXcape on Pexels (https://www.pexels.com/video/supermarket-empty-shelves-3929080/), free to use under the Pexels License (https://www.pexels.com/license/). It's resized, and played forward then backward.
- Footage in the screenshots: Pexels ("Supermarket Empty Shelves" by CityXcape; checkout clip by Kiwi and Camera), Pexels License.

## License

**AGPL-3.0** (see [LICENSE](LICENSE)). This project uses Ultralytics YOLO, which is licensed AGPL-3.0, so this project is AGPL-3.0 too. In plain words: you can use, change and share it for free. If you share a changed version, or run a changed version as an online service, you must publish your source code under the same license. The included model files (`models/shelf_best.pt`, `models/products_best.pt` and `models/shelf_cls.pt`, trained by me, and `models/yolo11s.pt` from Ultralytics) are covered by the same terms. For closed-source commercial use, Ultralytics sells an enterprise license.

Copyright © 2026 Hassan Raza.
