#!/usr/bin/env python3
"""Cut every product out of your shelf photos, so you can sort them into category folders for training.
  python tools/crop_products.py --photos my_shelf_photos --out my_crops
Then make folders like my_categories/train/drinks, my_categories/train/shampoo ... and drag the crops into them
(keep about 1 in 5 for my_categories/val/<same names>), and run:  python tools/train.py categories --data my_categories"""
import argparse, os, sys, glob
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE)
import cv2
from cctv import config
from cctv.misplaced import square_crop

def main():
    p = argparse.ArgumentParser(); p.add_argument("--photos", required=True); p.add_argument("--out", required=True); p.add_argument("--conf", type=float, default=0.35)
    a = p.parse_args()
    from ultralytics import YOLO
    det = YOLO(os.path.join(HERE, config.load()["misplaced"]["detector"])); os.makedirs(a.out, exist_ok=True); n = 0
    files = sorted(sum([glob.glob(os.path.join(a.photos, e)) for e in ("*.jpg", "*.jpeg", "*.png", "*.JPG", "*.JPEG", "*.PNG")], []))
    for f in files:
        im = cv2.imread(f)
        if im is None: continue
        r = det(im, imgsz=960, conf=a.conf, max_det=600, verbose=False)[0]
        for i, b in enumerate(r.boxes.xyxy.cpu().numpy()):
            if min(b[2] - b[0], b[3] - b[1]) < 20: continue
            cv2.imwrite(os.path.join(a.out, "%s_%03d.jpg" % (os.path.splitext(os.path.basename(f))[0], i)), square_crop(im, b, size=160)); n += 1
    print("Saved %d product pictures from %d photos to %s" % (n, len(files), a.out))

if __name__ == "__main__":
    main()
