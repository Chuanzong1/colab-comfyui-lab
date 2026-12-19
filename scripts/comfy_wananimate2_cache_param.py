# -*- coding: utf-8 -*-
"""ComfyUI API 工作流：WanAnimate2ToVideo（Wan2.2-Animate ComfyUI 原生节点）。
提交 -> 轮询 /history -> 取 /view 下载。
"""
import json
import sys
import time

import requests

BASE = sys.argv[1] if len(sys.argv) > 1 else "https://ultimately-threatening-emma-nutten.trycloudflare.com"
OUT_PREFIX = sys.argv[2] if len(sys.argv) > 2 else "wananim2_test"
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 42
IMG = sys.argv[4] if len(sys.argv) > 4 else "cat_mycat_upright.png"
STEPS = int(sys.argv[5]) if len(sys.argv) > 5 else 20
POSE_STRENGTH = float(sys.argv[6]) if len(sys.argv) > 6 else 1.0
REF_STRENGTH = float(sys.argv[7]) if len(sys.argv) > 7 else 1.0

WF = {
    "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan_animate_2_int8_convrot.safetensors", "weight_dtype": "default"}},
    "2": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8.0}},
    "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan"}},
    "4": {"class_type": "CLIPTextEncode", "inputs": {"text": "A grey tabby cat dancing upright, full body, photorealistic, studio lighting", "clip": ["3", 0]}},
    "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, low quality, deformed, watermark, text", "clip": ["3", 0]}},
    "6": {"class_type": "VAELoader", "inputs": {"vae_name": "Wan2_1_VAE_bf16.safetensors"}},
    "7": {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "clip_vision_h.safetensors"}},
    "8": {"class_type": "LoadImage", "inputs": {"image": IMG}},
    "9": {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["7", 0], "image": ["8", 0], "crop": "none"}},
    "10": {"class_type": "LoadVideo", "inputs": {"file": "src_pose_tracked.mp4"}},
    "16": {"class_type": "GetVideoComponents", "inputs": {"video": ["10", 0]}},
    "11": {"class_type": "WanAnimate2ToVideo", "inputs": {
        "positive": ["4", 0], "negative": ["5", 0], "vae": ["6", 0],
        "width": 528, "height": 704, "length": 77, "batch_size": 1,
        "video_frame_offset": 0, "pose_strength": POSE_STRENGTH,
        "pose_start_percent": 0.0, "pose_end_percent": 1.0,
        "reference_image_strength": REF_STRENGTH,
        "reference_image": ["8", 0], "pose_video": ["16", 0], "clip_vision_output": ["9", 0]}},
    "12": {"class_type": "KSampler", "inputs": {
        "model": ["17", 0], "seed": SEED, "steps": STEPS, "cfg": 1.0,
        "sampler_name": "euler", "scheduler": "simple",
        "positive": ["11", 0], "negative": ["11", 1], "latent_image": ["11", 2], "denoise": 1.0}},
    "13": {"class_type": "VAEDecode", "inputs": {"samples": ["12", 0], "vae": ["6", 0]}},
    "14": {"class_type": "CreateVideo", "inputs": {"images": ["13", 0], "fps": 30}},
    "15": {"class_type": "SaveVideo", "inputs": {"video": ["14", 0], "filename_prefix": OUT_PREFIX, "format": "mp4"}},
    "17": {"class_type": "WanAnimate2Cache", "inputs": {"model": ["2", 0], "device": "cpu", "dtype": "default"}},
}


def main():
    S = requests.Session()
    S.trust_env = False
    r = S.get(BASE + "/system_stats", timeout=20)
    print("stats", r.status_code, r.json()["devices"][0]["vram_free"] / 1e9, "GB free", flush=True)

    body = {"prompt": WF, "client_id": "dsh-wananimate2"}
    r = S.post(BASE + "/prompt", json=body, timeout=60)
    print("prompt", r.status_code, r.text[:600], flush=True)
    if r.status_code != 200:
        return 1
    j = r.json()
    pid = j.get("prompt_id")
    if not pid:
        return 1
    print("prompt_id", pid, flush=True)

    t0 = time.time()
    last = 0
    for _ in range(400):
        time.sleep(5)
        try:
            h = S.get(BASE + "/history/" + pid, timeout=30).json()
        except Exception as e:
            print("history err", type(e).__name__, flush=True)
            continue
        if pid in h:
            entry = h[pid]
            st = entry.get("status", {})
            print("done in %.0fs status=%s" % (time.time() - t0, json.dumps(st)[:300]), flush=True)
            outs = entry.get("outputs", {})
            print("outputs:", json.dumps(outs)[:500], flush=True)
            open(r"E:\connect\AI-Server\colab\out\wananim2_history.json", "w").write(json.dumps(entry)[:20000])
            for node_id, out in outs.items():
                for key in ("images", "videos", "gifs"):
                    for im in out.get(key, []):
                        fn = im.get("filename")
                        if not fn:
                            continue
                        q = {"filename": fn, "subfolder": im.get("subfolder", ""), "type": im.get("type", "output")}
                        v = S.get(BASE + "/view", params=q, timeout=120)
                        p = r"E:\connect\AI-Server\colab\out\%s" % fn
                        open(p, "wb").write(v.content)
                        print("saved", p, len(v.content), flush=True)
            return 0
        if time.time() - t0 - last > 60:
            last = time.time() - t0
            print("waiting %.0fs..." % (time.time() - t0), flush=True)
    print("timeout", flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())


