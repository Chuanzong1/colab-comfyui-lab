# 发布文案（B站 / 抖音）

> 配套仓库：https://github.com/Chuanzong1/colab-comfyui-lab

## B站 标题候选

1. 《0 本地安装！用 Google Colab 免费算力跑 ComfyUI，把自家猫做成「剪同款」》
2. 《我拿一支白模舞，把我家猫塞了进去 —— Colab + ComfyUI + WanAnimate2 全流程》
3. 《不装软件不占显卡：157 CU 的 Colab 算力能干嘛？实测跑 Wan2.2-Animate》

## 简介

电脑上什么都不用装。Google AI Pro 订阅里的 Colab 计算单元，开着 L4 24G 的机器——
ComfyUI 0.49 跑在上面，一条 cloudflared 隧道把界面开进浏览器，所有生成用 HTTP API 在后台跑。

实测数据（全是真的）：
- L4 跑 Wan2.2-Animate-2 的 int8 量化版：16 分钟一条（81 帧 528×704）
- 真猫照片直接喂会糊 → 先用 Flux Kontext 把照片编辑成「同一只猫」的直立全身照（98 秒），再喂 WanAnimate
- SDXL 1024×1024 25 步 18 秒
- 200 CU ≈ 70 小时 L4 ≈ 200+ 条视频

踩过的 8 个坑、三套 ComfyUI API 工作流 JSON、脚本全部开源：
https://github.com/Chuanzong1/colab-comfyui-lab

## 标签

`#AI绘画` `#ComfyUI` `#Colab` `#WanAnimate` `#AI视频` `#剪同款` `#Flux` `#开源自部署` `#AI教程`

## 封面建议

- 左：白模双人舞（baimo 原片第一帧）
- 中：自家猫照片（趴着）
- 右：直立猫的 Flux Kontext 结果 + 成片抽帧
- 大字标题：「不用装软件 把自家猫做成剪同款」

## 一句话卖点

「ComfyUI 有完整 API，完全后台跑，不占你的屏幕——本地只是发几个 HTTP 请求。」
