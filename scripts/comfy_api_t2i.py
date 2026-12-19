# -*- coding: utf-8 -*-
"""ComfyUI 纯 API 文生图（不碰 UI、不占桌面）。
POST /prompt -> poll /history/{id} -> GET /view -> save png
"""
import json
import sys
import time

import os
import requests

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8188"
PROMPT = " ".join(sys.argv[2:]) if len(sys.argv) > 2 else "a grey tabby cat standing upright on hind legs, studio photo, soft lighting"

WF = {
    "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "sd_xl_base_1.0.safetensors"}},
    "2": {"class_type": "CLIPTextEncode", "inputs": {"text": PROMPT, "clip": ["1", 1]}},
    "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, low quality, deformed, watermark, text", "clip": ["1", 1]}},
    "4": {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
    "5": {"class_type": "KSampler", "inputs": {
        "seed": 12345, "steps": 25, "cfg": 7.0, "sampler_name": "euler", "scheduler": "normal",
        "denoise": 1.0, "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0]}},
    "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
    "7": {"class_type": "SaveImage", "inputs": {"filename_prefix": "api_t2i", "images": ["6", 0]}},
}

S = requests.Session()
S.trust_env = False  # trycloudflare 直连可通


def main():
    r = S.get(BASE + "/system_stats", timeout=20)
    print("stats", r.status_code, r.json()["devices"][0]["name"])

    body = {"prompt": WF, "client_id": "dsh-api-client"}
    r = S.post(BASE + "/prompt", json=body, timeout=60)
    print("prompt", r.status_code, r.text[:300])
    r.raise_for_status()
    pid = r.json()["prompt_id"]

    t0 = time.time()
    for _ in range(120):
        h = S.get(BASE + "/history/" + pid, timeout=30).json()
        if pid in h:
            entry = h[pid]
            outs = entry.get("outputs", {})
            imgs = outs.get("7", {}).get("images", [])
            print("done in %.1fs, images:" % (time.time() - t0), imgs)
            for i, im in enumerate(imgs):
                q = {"filename": im["filename"], "subfolder": im.get("subfolder", ""), "type": im.get("type", "output")}
                v = S.get(BASE + "/view", params=q, timeout=60)
                os.makedirs("out", exist_ok=True)
                p = os.path.join("out", "comfy_api_test_%d.png" % i)
                open(p, "wb").write(v.content)
                print("saved", p, len(v.content))
            return 0
        time.sleep(3)
    print("timeout waiting history")
    return 1


if __name__ == "__main__":
    sys.exit(main())

