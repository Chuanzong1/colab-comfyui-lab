# 用 Google Colab 的算力跑 ComfyUI：零本地安装，把自家猫做成「剪同款」视频

> 实测记录 · 2026-12 · 全部数字来自真实运行，不是估算
> 环境：Google AI Pro 订阅里的 **Colab 计算单元** → NVIDIA **L4 24 GB**

---

## 这个仓库是什么

我把「用 Google Colab 白嫖算力跑 ComfyUI + 动作迁移」这套流程完整跑了一遍，踩完坑后把能复用的东西都留在这里：

- `scripts/` —— 能直接跑的脚本（环境搭建 / ComfyUI API 调用 / Flux Kontext 直立化 / WanAnimate2 动作迁移 / 合成）
- `workflows/` —— 三套 **ComfyUI API 工作流 JSON**（SDXL 文生图、Flux Kontext 编辑、WanAnimate2ToVideo 动作迁移）
- `images/` —— 实际跑的对比图
- `wananim2_mycat_real_upright.mp4` —— 真实产物：把自家狸花猫的照片做成 81 帧 528×704 的跳舞视频

**核心结论：ComfyUI 有完整 HTTP API，可以完全在后台驱动，不需要打开 UI、不需要占用本地屏幕。** 本地什么都不用装——只是发 HTTP 请求。

---

## 先看结果

| 步骤 | 图 |
|---|---|
| ① 真猫照片直接喂 WanAnimate → **糊**（参考图姿态不合格） | `images/03_direct_realcat_fail_grid.png` |
| ② Flux Kontext 把真猫照片编辑成直立全身照（98 秒） | `images/01_kontext_upright.png` |
| ③ 直立版喂 WanAnimate2ToVideo → 成片（962 秒 / 81 帧） | `images/02_wananim2_result_grid.png` |
| ④ 用 SDXL 生成的直立猫做对照组（962 秒） | `images/04_sdxl_validation_grid.png` |
| ⑤ SDXL 文生图 API 测试（18.2 秒） | `images/05_sdxl_t2i_api_test.png` |

关键经验：**Wan-Animate 对参考图姿态极其挑**（要求正面、直立、四肢舒展）。
真猫照片是趴着的 → 直出必糊。正确做法是先用 Flux Kontext 把真猫照片「直立化」（保留花纹/脸），再喂 WanAnimate。

---

## 0. 你需要什么

- 一个带 **Colab 计算单元** 的 Google 订阅（Google AI Pro / One）。余额 200 CU 起步，L4 约 2.7 CU/小时。
- 本机 Python 3.12 + `google-colab-cli`（官方 CLI）：
  ```bash
  py -3.12 -m pip install --user google-colab-cli
  ```
- 第一次要 OAuth 授权一次（浏览器点一下）。
- 一个能访问 Colab 的网络环境（国内需要代理）。

---

## 1. 起一台带 GPU 的 Colab 会话

```bash
colab new -s comfy --gpu L4
colab status -s comfy
```

> 实测：`--gpu A100 --high-mem` 长期 `503 Service Unavailable`（容量抢不到，不是权限问题）；
> **L4 基本随时能拿到**。A100 40G 实测**放不下** Wan2.2-Animate 14B（VAE decode 时 OOM），别浪费时间。

## 2. 在 Colab 上装 ComfyUI + 打隧道

把 `scripts/setup_comfy.sh` 传到 Colab 的 `/content/` 并后台执行（也可以直接照抄命令）：

```bash
git clone --depth 1 https://github.com/comfyanonymous/ComfyUI.git /content/ComfyUI
cd /content/ComfyUI && python -m pip install -q -r requirements.txt
# 下 cloudflared（Linux 版）并起服务
curl -L -s https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 \
  -o /usr/local/bin/cloudflared && chmod +x /usr/local/bin/cloudflared
python main.py --listen 0.0.0.0 --port 8188 > /content/comfy.log 2>&1 &
cloudflared tunnel --url http://127.0.0.1:8188 --no-autoupdate --protocol http2 > /content/tunnel.log 2>&1 &
```

约 90 秒后，从 `/content/tunnel.log` 里找 `https://xxxx.trycloudflare.com` —— **浏览器打开就是完整 ComfyUI 界面**。
全程本机零安装。

> 实测装出来的版本：ComfyUI 0.49.0，torch 2.14.1+cu130，Python 3.13.18，L4 23.7 GB 显存 / 56.8 GB 内存。

## 3. 后台调 API（不开 UI）

ComfyUI 的 API 就三招：

```python
# 提交工作流
r = requests.post(f"{BASE}/prompt", json={"prompt": WF, "client_id": "me"})   # -> prompt_id
# 轮询
h = requests.get(f"{BASE}/history/{prompt_id}").json()
# 取结果
v = requests.get(f"{BASE}/view", params={"filename": ..., "subfolder": ..., "type": "output"})
```

`scripts/comfy_api_t2i.py` 是最小可跑示例：SDXL base 1.0、1024×1024、25 步，**18.2 秒**出一张图。
`workflows/sdxl_txt2img.json` 是它的节点图（7 个节点）。

**查节点签名**：`GET {BASE}/object_info/{节点名}`（比整个 object_info 小很多，不会断）。

## 4. 「剪同款」核心：WanAnimate2ToVideo

ComfyUI 0.49 原生自带 `WanAnimate2ToVideo` —— 描述就是「用一段视频驱动参考图里的角色，复制脸部动画、身体动作和手势」。

### 4.1 权重（放 `/content/ComfyUI/models/` 对应子目录）

| 文件 | 大小 |
|---|---|
| `diffusion_models/wan_animate_2_int8_convrot.safetensors` | 16.65 GB |
| `text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors` | 6.74 GB |
| `vae/Wan2_1_VAE_bf16.safetensors` | 0.25 GB |
| `clip_vision/clip_vision_h.safetensors` | 1.26 GB |

全部来自 `Comfy-Org/Wan-Animate-2`，用 `hf_hub_download(..., local_dir="/content/ComfyUI/models")` 一行搞定
（Colab 到 HF 的带宽很快，25 GB 一两分钟）。

### 4.2 节点连线（`workflows/wananimate2_to_video.json` 可直接 POST）

```
UNETLoader → ModelSamplingSD3(shift=8)
DualCLIPLoader(umt5, type=wan) → CLIPTextEncode ×2
LoadImage(直立猫) → CLIPVisionEncode ─→ clip_vision_output
LoadVideo(pose) → GetVideoComponents → pose_video (IMAGE)
WanAnimate2ToVideo(positive, negative, vae, width, height, length, ...)
    → positive / negative / latent
KSampler(euler, simple, cfg 1.0, steps 20, seed 42) → VAEDecode → CreateVideo(fps=30) → SaveVideo
```

⚠️ 坑：`LoadVideo` 输出的是 **VIDEO**，而 `pose_video` 要 **IMAGE** —— 中间必须插一个 `GetVideoComponents` 拆帧。

### 4.3 骨架视频（pose_video）从哪来

Wan2.2 官方仓库的 `wan/modules/animate/preprocess/preprocess_data.py`（ViTPose + 人脸检测），
输出 `src_pose.mp4`（纯骨架）/ `src_face.mp4` / `src_ref.png`。
需要 `process_checkpoint/**`（也在 Wan-AI/Wan2.2-Animate-14B 仓库里）。

### 4.4 实测

- **77 帧 / 528×704 / 20 步 → 962 秒（16 分钟）** on L4（int8 权重）
- 输出 81 帧 2.7 秒 528×704
- 比 Modal 的 A100 80G（5 分钟一条）慢 3 倍，但走的是 Colab 订阅额度，不另花钱

### 4.5 加速：WanAnimate2Cache（30 步压进会话寿命内）

把 `WanAnimate2Cache` 插在 `ModelSamplingSD3` 与 `KSampler` 之间（inputs: `model` / `device=cpu` / `dtype=default`），
它会缓存 pose 视频的 per-block 激活，省掉每个采样步重复算 pose 分支：

| 配置 | 耗时 |
|---|---|
| 20 步，无缓存 | 984 秒 |
| **30 步 + 缓存** | **920 秒** |

代价：~12.5 GB 系统 RAM（L4 会话有 56.8 GB，够）。
脚本：`scripts/comfy_wananimate2_cache.py`，成片：`wananim2_mycat_real_upright_s30cache.mp4`。

**但步数不是「自然度」的解**：30 步版与 20 步版观感几乎一样，运动帧差 1.72 vs 1.74。
加步数只改了细节，没改「动作幅度小、略显僵」这件事。

### 4.7 seed 影响巨大（比步数重要得多）

同一参考图、同一骨架、同 20 步 + Cache，只换 seed：

| seed | 耗时 | 运动帧差 | 观感 |
|---|---|---|---|
| 42 | 984 s（无缓存） | 1.74 | 站桩、小幅挥手、偏僵 |
| **7** | 662 s（Cache） | **3.48** | 手臂张开、嘴会张、干净 —— 综合最好 |
| 123 | 641 s（Cache） | 3.70 | 动作最大，但部分帧运动模糊、发虚 |
| 2025 | 639 s（Cache） | 2.55 | 中等幅度，较自然 |

**换 seed 导致的运动量差异（2 倍）远大于 20→30 步的变化（1.72 vs 1.74）。**
想「更自然」：多刷几个 seed 挑片，比加步数划算。脚本 `scripts/comfy_wananimate2_cache_param.py` 支持
`argv[6]=pose_strength`、`argv[7]=reference_image_strength` 调参。

seed7 成片：`wananim2_mycat_real_upright_seed7.mp4`（662 秒）。

### 4.6 Colab 会话寿命是硬约束（实测）

L4 会话从创建起 **约 27–36 分钟**被回收（正在跑任务也一样，`No active sessions found`、隧道 530、`/content` 清空）。
所以一条任务必须在「剩余寿命」内完成：装环境 3–5 分钟（克隆 + pip + 下权重 1–2 分钟）后只剩 ~30 分钟
→ 20 步（16 分钟）可以，30 步无缓存（24 分钟）会来不及。
→ 想跑 30 步就上 `WanAnimate2Cache`（920 秒）；或者拆成多个 20 步的短任务跑完立刻下载。

## 5. 真猫照片要「直立化」：Flux Kontext

直接拿真猫照片（趴着）做参考图 → **糊片**（`images/03_direct_realcat_fail_grid.png`）。
FIX：先让 Flux Kontext 做「同一只猫的直立全身照」编辑（保留虎斑纹/圆脸/大眼）：

| 文件 | 来源 |
|---|---|
| `diffusion_models/flux1-dev-kontext_fp8_scaled.safetensors` (11.9 GB) | `Comfy-Org/Flux-1-Kontext-Dev` |
| `text_encoders/clip_l.safetensors` | `comfyanonymous/flux_text_encoders` |
| `text_encoders/t5xxl_fp8_e4m3fn_scaled.safetensors` | 同上 |
| `vae/ae.safetensors` (335 MB) | `modelzpalace/ae.safetensors`（官方仓库 gated，用镜像） |

工作流：`workflows/flux_kontext_upright.json`（`FluxKontextImageScale → VAEEncode → ReferenceLatent → FluxGuidance(2.5) → KSampler → VAEDecode → SaveImage`）

Prompt：
> Edit this photo: turn the cat into a full-body studio photo of the SAME cat standing upright on its hind legs like a person, facing the camera, front view, both front paws lifted slightly to the sides, full body visible from ears to feet. Keep its exact grey tabby fur pattern, round face, big yellow-green eyes and ear shape. Clean neutral light-grey seamless studio background, soft even studio lighting, photorealistic, sharp focus.

**实测：98 秒 / 880×1184 / 20 步。**

---

## 6. 踩坑记录（都是真金白银踩出来的）

1. **Colab 会话会被回收**（实测从创建起 ≈36 分钟，任务正在跑也会被回收；`No active sessions found`、`/content` 全部清空）→
   关键产物及时下载，模型权重可以重下（1–2 分钟）；每次重建环境约 3–5 分钟。
2. **`colab exec` 的 WebSocket 经常卡住/断**（30 秒无输出超时；`--timeout` 可调）；
   传大文件走 Jupyter contents API 的 PUT（路径要带 `content/` 前缀，否则 500）。
3. **`LoadVideo` 输出 VIDEO，不是 IMAGE** → 必须 `GetVideoComponents`（`pose_video, received_type(VIDEO) mismatch input_type(IMAGE)`）。
4. **WanAnimate 要求参考图「正面、直立、四肢舒展」**；趴姿猫照片 → 糊片。先用 Flux Kontext 直立化。
5. **官方 FLUX gated 仓库 401**：`Comfy-Org/flux1-kontext-dev_ComfyUI_repackaged` 和 `black-forest-labs/FLUX.1-schnell` 都拿不到 →
   用 `Comfy-Org/Flux-1-Kontext-Dev` + `comfyanonymous/flux_text_encoders` + `modelzpalace/ae.safetensors`。
6. **`colab upload` 走代理常 `SSL EOF`**，换 PUT 到 runtime 的 `/api/contents/`（colab_put.py）。
7. **40G A100 放不下 14B**（VAE decode 时 39.49 GiB 吃满、OOM）—— 不是慢，是根本不行。80G 是正解但难抢。
8. **40G 占着会让 80G 申请被拒**（`too many active sessions`）→ 抢 80G 前先 `colab stop`。

---

## 7. 成本 & 账单（实测）

| 项 | 值 |
|---|---|
| 订阅余额 | 200 CU 起（实测 163.84 → 157.89 之间消耗） |
| L4 费率 | ≈ 2.3–2.7 CU/小时 |
| 一条 WanAnimate2 成片 | 16 分钟 ≈ 0.7 CU |
| 一次 Flux Kontext 直立化 | 98 秒 ≈ 0.07 CU |
| 一次 SDXL 1024 图 | 18 秒 |
| A100 80G | 10.99 CU/小时（但几乎抢不到） |

200 CU ≈ 70 小时 L4 ≈ 能出 200+ 条 16 分钟级别的视频。

---

## 8. 文件清单

```
scripts/
  setup_comfy.sh            Colab 上装 ComfyUI + cloudflared 隧道
  comfy_api_t2i.py          SDXL 文生图（POST /prompt → /history → /view）
  comfy_kontext_upright.py  Flux Kontext：真猫照片 → 直立全身照
  comfy_wananimate2.py      WanAnimate2ToVideo：参考图 + 骨架 → 动作迁移成片
  comfy_wananimate2_cache.py 同上 + WanAnimate2Cache（30 步 920 秒）
  comfy_wananimate2_cache_param.py 参数化版（argv[6] pose_strength, argv[7] reference_image_strength）
  crop_follow.py            PIL 逐帧跟踪左右舞者 → 640×720 跟随裁切
  compose_final.py          合成：擦白模 → u2net 抠像贴回（需 rembg）
workflows/
  sdxl_txt2img.json
  flux_kontext_upright.json
  wananimate2_to_video.json
images/                     对比图（见上面「先看结果」）
wananim2_mycat_real_upright.mp4         真实产物（20 步）
wananim2_mycat_real_upright_s30cache.mp4 真实产物（30 步 + Cache）
wananim2_mycat_real_upright_seed7.mp4   真实产物（seed 7，Cache，运动量最大）
```

用法举例（改掉 `BASE` 为你自己的 tunnel 地址）：

```bash
python scripts/comfy_wananimate2.py https://<your-tunnel>.trycloudflare.com test 42 cat_mycat_upright.png 20
#   argv: base_url out_prefix seed reference_image_name steps
python scripts/comfy_kontext_upright.py https://<your-tunnel>.trycloudflare.com ref_mycat.png kontext_upright 1234
python scripts/comfy_api_t2i.py https://<your-tunnel>.trycloudflare.com "a cat standing upright"
```

---

## 9. 没做完的部分（诚实清单）

- L4 上 int8 生成一条要 16 分钟；「像不像自己的猫」达标了，但**画面自然度**还有提升空间（动作幅度小、偶有糊边）。
  下一步实验方向：steps 30、换 seed、调 `pose_strength` / `reference_image_strength`。
- 只跑了左舞者（狸花猫），双猫（右舞者 + 橘猫）还没合成回原片。
- steps 30 + WanAnimate2Cache 已跑完（920 秒）：和 20 步观感一致，**步数不是自然度瓶颈**。
- **seed 7（Cache，662 秒）运动量翻倍（3.48 vs 1.74）**，观感更有活力 → 下一步多刷 seed 挑片，
  或调 `pose_strength` / `reference_image_strength`（脚本参数已留好）。
- seed 123 / 2025 后续都跑完了（641 s / 639 s）；综合看 seed 7 最好。
- 每次重建会话能跑 1–2 条 20 步（Cache 版约 640–660 秒一条）。

---

## License

MIT —— 脚本随便用；实测数据请注明来源。
