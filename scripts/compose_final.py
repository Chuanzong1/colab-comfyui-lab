"""Compose with u2net cut-outs, after erasing the mannequin inside the paste box.

Erasing first means a slightly imperfect cat matte cannot reveal the white mannequin behind it.

Usage: python compose_final.py <baimo.mp4> <cat_left.mp4> <cat_right.mp4> <out.mp4>
"""
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter
from rembg import new_session, remove

TMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_final_tmp")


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


def harden(img, th=110):
    a = np.asarray(img.convert("RGBA"), dtype=np.uint8).copy()
    alpha = a[:, :, 3]
    alpha = np.where(alpha > th, 255, 0).astype(np.uint8)
    a[:, :, 3] = alpha
    out = Image.fromarray(a)
    m = out.split()[-1].filter(ImageFilter.GaussianBlur(2))
    out.putalpha(m)
    return out


def main():
    plate, lcat, rcat, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    os.makedirs(TMP, exist_ok=True)
    pdir, ldir, rdir, odir = (os.path.join(TMP, x) for x in ("plate", "left", "right", "out"))
    os.makedirs(odir, exist_ok=True)
    pfiles = dump(plate, pdir)
    lfiles = dump(lcat, ldir)
    rfiles = dump(rcat, rdir)
    n = min(len(pfiles), len(lfiles), len(rfiles))
    print("frames", n, flush=True)
    sess = new_session("u2net")

    cuts = {}
    for tag, d, fs in (("left", ldir, lfiles), ("right", rdir, rfiles)):
        arr = []
        for i in range(n):
            im = Image.open(os.path.join(d, fs[i])).convert("RGB")
            arr.append(harden(remove(im, session=sess)))
        cuts[tag] = arr
        print("cut", tag, n, flush=True)

    last = {"left": None, "right": None}
    for i in range(n):
        pf = Image.open(os.path.join(pdir, pfiles[i])).convert("RGB")
        W, H = pf.size
        L = np.asarray(pf.convert("L"), dtype=np.uint8)
        for side in ("left", "right"):
            b = bbox_of(L, side) or last[side]
            if b is None:
                continue
            last[side] = b
            x0, y0, x1, y1 = b
            pad_x = int((x1 - x0) * 0.24)
            pad_y = int((y1 - y0) * 0.16)
            x0, y0 = max(0, x0 - pad_x), max(0, y0 - pad_y)
            x1, y1 = min(W, x1 + pad_x), min(H, y1 + pad_y)
            bw, bh = x1 - x0, y1 - y0
            if bw < 8 or bh < 8:
                continue
            # 1) erase the mannequin inside the box with surrounding backdrop colour
            roi = np.asarray(pf.crop((x0, y0, x1, y1)), dtype=np.float32)
            band = max(2, bw // 10)
            edge = np.concatenate([
                roi[:band, :, :].reshape(-1, 3), roi[-band:, :, :].reshape(-1, 3),
                roi[:, :band, :].reshape(-1, 3), roi[:, -band:, :].reshape(-1, 3)])
            bg = np.median(edge, axis=0)
            pf.paste(tuple(int(v) for v in bg), (x0, y0, x1, y1))
            # 2) paste the cat
            cat = cuts[side][i].resize((bw, bh), Image.LANCZOS)
            pf.paste(cat, (x0, y0), cat)
        pf.save(os.path.join(odir, "%04d.png" % i))
        if i % 10 == 0:
            print("frame", i, flush=True)

    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", "30", "-i",
                    os.path.join(odir, "%04d.png"), "-c:v", "libx264", "-crf", "20",
                    "-pix_fmt", "yuv420p", out], check=True)
    print("composed ->", out)


if __name__ == "__main__":
    main()
