# -*- coding: utf-8 -*-
"""ComfyUI Flux Kontext: 把真实猫照片编辑成「同一只猫」的直立全身照（保留花纹/脸）。
用法: py -3.12 comfy_kontext_upright.py <base_url> <input_image> <out_prefix> <seed>
"""
import json
import sys
import time

import os
import requests

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8188"
IMAGE = sys.argv[2] if len(sys.argv) > 2 else "ref_mycat.png"
PREFIX = sys.argv[3] if len(sys.argv) > 3 else "kontext_upright"
SEED = int(sys.argv[4]) if len(sys.argv) > 4 else 1234

PROMPT = (
    "Edit this photo: turn the cat into a full-body studio photo of the SAME cat standing upright "
    "on its hind legs like a person, facing the camera, front view, both front paws lifted slightly "
    "to the sides, full body visible from ears to feet. Keep its exact grey tabby fur pattern, round "
    "face, big yellow-green eyes and ear shape. Clean neutral light-grey seamless studio background, "
    "soft even studio lighting, photorealistic, sharp focus."
)

WF = {
    "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux1-dev-kontext_fp8_scaled.safetensors", "weight_dtype": "default"}},
    "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "clip_l.safetensors", "clip_name2": "t5xxl_fp8_e4m3fn_scaled.safetensors", "type": "flux"}},
    "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
    "4": {"class_type": "LoadImage", "inputs": {"image": IMAGE}},
    "5": {"class_type": "FluxKontextImageScale", "inputs": {"image": ["4", 0]}},
    "6": {"class_type": "VAEEncode", "inputs": {"pixels": ["5", 0], "vae": ["3", 0]}},
    "7": {"class_type": "CLIPTextEncode", "inputs": {"text": PROMPT, "clip": ["2", 0]}},
    "8": {"class_type": "ReferenceLatent", "inputs": {"conditioning": ["7", 0], "latent": ["6", 0]}},
    "9": {"class_type": "FluxGuidance", "inputs": {"conditioning": ["8", 0], "guidance": 2.5}},
    "10": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["7", 0]}},
    "11": {"class_type": "KSampler", "inputs": {
        "model": ["1", 0], "seed": SEED, "steps": 20, "cfg": 1.0,
        "sampler_name": "euler", "scheduler": "simple",
        "positive": ["9", 0], "negative": ["10", 0], "latent_image": ["6", 0], "denoise": 1.0}},
    "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["3", 0]}},
    "13": {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": PREFIX}},
}


def main():
    S = requests.Session()
    S.trust_env = False
    r = S.post(BASE + "/prompt", json={"prompt": WF, "client_id": "dsh-kontext"}, timeout=60)
    print("prompt", r.status_code, r.text[:500], flush=True)
    if r.status_code != 200:
        return 1
    pid = r.json().get("prompt_id")
    t0 = time.time()
    while time.time() - t0 < 1800:
        time.sleep(4)
        try:
            h = S.get(BASE + "/history/" + pid, timeout=30).json()
        except Exception:
            continue
        if pid in h:
            e = h[pid]
            print("done %.0fs" % (time.time() - t0), e.get("status", {}).get("status_str"), flush=True)
            for nid, out in e.get("outputs", {}).items():
                for im in out.get("images", []):
                    q = {"filename": im["filename"], "subfolder": im.get("subfolder", ""), "type": im.get("type", "output")}
                    v = S.get(BASE + "/view", params=q, timeout=120)
                    os.makedirs("out", exist_ok=True)
                    p = os.path.join("out", im["filename"])
                    open(p, "wb").write(v.content)
                    print("saved", p, len(v.content), flush=True)
            return 0
    print("timeout")
    return 1


if __name__ == "__main__":
    sys.exit(main())

