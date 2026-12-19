#!/bin/bash
set -x
cd /content
if [ ! -d ComfyUI ]; then
  git clone --depth 1 https://github.com/comfyanonymous/ComfyUI.git
fi
cd ComfyUI
python -m pip install -q -r requirements.txt
curl -L -s https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o /usr/local/bin/cloudflared
chmod +x /usr/local/bin/cloudflared
nohup python main.py --listen 0.0.0.0 --port 8188 > /content/comfy.log 2>&1 &
echo $! > /content/comfy.pid
sleep 20
nohup /usr/local/bin/cloudflared tunnel --url http://127.0.0.1:8188 --no-autoupdate --protocol http2 > /content/tunnel.log 2>&1 &
echo $! > /content/tunnel.pid
sleep 10
echo SETUP_DONE
