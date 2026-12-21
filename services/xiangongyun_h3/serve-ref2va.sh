#!/bin/sh
set -eu

revision=12253298adb81e36757eabebb81d2ba1c0cc70cc
snapshot="${H3_HUB_CACHE_ROOT:-/models}/models--MiniMaxAI--MiniMax-H3/snapshots/$revision"

case "${H3_PROFILE:-four-gpu}" in
    four-gpu)
        set -- --num-gpus 4 --ulysses-degree 4 --performance-mode speed
        ;;
    single-gpu-offload)
        set -- --num-gpus 1 --tp-size 1 --ulysses-degree 1 \
            --performance-mode memory --layerwise-offload-components dit,text_encoder,vae \
            --dit-offload-prefetch-size 1 --dit-layerwise-resident-layers 0 \
            --enable-torch-compile false
        ;;
    *)
        printf 'Unknown H3_PROFILE: %s\n' "$H3_PROFILE" >&2
        exit 2
        ;;
esac

for file in LICENSE Ref2VA/model_index.json \
    Ref2VA/transformer/model.safetensors.index.json \
    Ref2VA/text_encoder/model.safetensors.index.json \
    Ref2VA/audio_vae/model.safetensors Ref2VA/video_vae/source/model.safetensors; do
    if [ ! -s "$snapshot/$file" ]; then
        printf 'Missing required file in pinned H3 snapshot %s: %s\n' "$revision" "$file" >&2
        exit 1
    fi
done

export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
exec sglang serve \
    --model-path "$snapshot" \
    --model-variant ref2va \
    "$@" \
    --host 127.0.0.1 \
    --port 30011
