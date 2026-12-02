#!/usr/bin/env python3
"""Train the models on photos from YOUR store (CPU is fine, a GPU is faster).

  Empty-shelf gaps:      python tools/train.py gaps       --data my_gaps/data.yaml
  Products on shelves:   python tools/train.py products   --data my_products/data.yaml
  Shelf categories:      python tools/train.py categories --data my_categories        (folders: train/<category>/*.jpg, val/<category>/*.jpg)

When it finishes, the new model is copied into models/ and config.json is updated to use it."""
import argparse, os, shutil, sys, json
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE)
from cctv import config

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("task", choices=["gaps", "products", "categories"])
    p.add_argument("--data", required=True, help="data.yaml (gaps/products) or a folder with train/ and val/ (categories)")
    p.add_argument("--epochs", type=int, default=None); p.add_argument("--imgsz", type=int, default=None)
    p.add_argument("--start", default=None, help="model to start from (default: the one the app uses now)")
    p.add_argument("--device", default="cpu", help="cpu, or 0 for the first NVIDIA GPU")
    a = p.parse_args()
    from ultralytics import YOLO
    cfg = config.load()
    if a.task == "categories":
        start = a.start or os.path.join(HERE, cfg["misplaced"]["classifier"]); ep, sz, out = a.epochs or 15, a.imgsz or 128, "shelf_cls_custom.pt"
        names = sorted(d for d in os.listdir(os.path.join(a.data, "train")) if os.path.isdir(os.path.join(a.data, "train", d)))
        print("Categories found:", ", ".join(names))
    else:
        key = ("shelf", "weights") if a.task == "gaps" else ("misplaced", "detector")
        start = a.start or os.path.join(HERE, cfg[key[0]][key[1]]); ep, sz = a.epochs or 40, a.imgsz or (640 if a.task == "products" else 480)
        out = "shelf_custom.pt" if a.task == "gaps" else "products_custom.pt"
    m = YOLO(start)
    r = m.train(data=a.data, epochs=ep, imgsz=sz, device=a.device, project=os.path.join(HERE, "runs"), name=a.task, exist_ok=True, patience=10, plots=True)
    best = os.path.join(str(m.trainer.save_dir), "weights", "best.pt"); dst = os.path.join(HERE, "models", out); shutil.copy(best, dst)
    if a.task == "categories": cfg["misplaced"]["classifier"] = "models/" + out
    elif a.task == "gaps": cfg["shelf"]["weights"] = "models/" + out
    else: cfg["misplaced"]["detector"] = "models/" + out
    config.save(cfg); print("\nDone. New model: models/%s (config.json now uses it). Training charts: %s" % (out, m.trainer.save_dir))
    if a.task == "categories": print("Your shelf rules can now use these categories:", ", ".join(names))

if __name__ == "__main__":
    main()
