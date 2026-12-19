"""Dynamic crop that follows one performer (PIL + numpy, no cv2).

Reads the baimo clip, per frame finds the white mannequin on the requested side,
crops a padded box around it and writes a 640x720 clip.

Usage: python crop_follow.py <src.mp4> <out.mp4> [left|right]
"""
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image

TMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_crop_tmp")
OUT_W, OUT_H = 640, 720


def dump(src, dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(dst, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-vsync", "0",
                    os.path.join(dst, "%04d.png")], check=True)
    return sorted(os.listdir(dst))


def bbox_of(a, side):
    h, w = a.shape
    mask = a > 205
    if side == "left":
        mask[:, int(w * 0.55):] = False
    else:
        mask[:, :int(w * 0.45)] = False
    ys, xs = np.where(mask)
    if len(xs) < 50:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def main():
    src, out = sys.argv[1], sys.argv[2]
    side = sys.argv[3] if len(sys.argv) > 3 else "left"
    os.makedirs(TMP, exist_ok=True)
    fdir = os.path.join(TMP, "frames")
    odir = os.path.join(TMP, "out")
    os.makedirs(odir, exist_ok=True)
    files = dump(src, fdir)

    boxes = []
    prev = None
    for fn in files:
        im = Image.open(os.path.join(fdir, fn)).convert("L")
        a = np.asarray(im, dtype=np.uint8)
        b = bbox_of(a, side) or prev
        boxes.append(b)
        prev = b

    # smooth
    sm = []
    for b in boxes:
        if b is None:
            sm.append(None)
            continue
        if sm and sm[-1] is not None:
            p = sm[-1]
            b = tuple(int(0.75 * p[i] + 0.25 * b[i]) for i in range(4))
        sm.append(b)

    fallback = min(b for b in sm if b) if any(sm) else (0, 0, 200, 400)
    for i, fn in enumerate(files):
        im = Image.open(os.path.join(fdir, fn)).convert("RGB")
        W, H = im.size
        b = sm[i] or fallback
        x0, y0, x1, y1 = b
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        bw = max((x1 - x0) * 1.7, 420)
        bh = max((y1 - y0) * 1.4, 620)
        cx0 = int(max(0, min(W - bw, cx - bw / 2)))
        cy0 = int(max(0, min(H - bh, cy - bh / 2)))
        crop = im.crop((cx0, cy0, int(cx0 + bw), int(cy0 + bh))).resize((OUT_W, OUT_H), Image.LANCZOS)
        crop.save(os.path.join(odir, "%04d.png" % i))

    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", "30", "-i",
                    os.path.join(odir, "%04d.png"), "-c:v", "libx264", "-crf", "18",
                    "-pix_fmt", "yuv420p", out], check=True)
    print("cropped", len(files), "frames ->", out)


if __name__ == "__main__":
    main()
