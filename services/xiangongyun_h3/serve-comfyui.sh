#!/bin/sh
# Pinngoo image only. Replace its default ComfyUI startup, never run both.
set -eu
umask 077
cd "${H3_COMFY_HOME:?set the preinstalled ComfyUI directory}"
test -f main.py
exec "${H3_COMFY_PYTHON:-python3}" main.py --listen 127.0.0.1 --port 8188 --disable-auto-launch --disable-metadata --verbose ERROR
