#!/bin/bash
# Bootstrap or switch a model on a GCP NVIDIA L4 (24 GiB Ada sm_89) VM.
# Uses Omacom's prebuilt llamacpp-cuda-x86 container image (llama.cpp v1.1.1 with sm_89 CUDA,
# Qwen4, Gemma 4, Inkling 2 Mini, DFlash2, MTP, Flash Attention q8_0), so startup needs zero
# compilation. Serves on 127.0.0.1:8081 only; reach it from the workstation via:
#
#   gcloud compute ssh oo-tdos-l4 --project=oo-tdos --zone=<zone> -- -N -L 0.0.0.0:8082:127.0.0.1:8081
#
# Usage on the GCP VM:
#   bash gcp-llama-setup.sh <profile>
# Profiles: gemma4-26b | qwen4 | devstral24 | qwen3-coder | inkling-iq3s | inkling-q4kxl | qwen38

set -euo pipefail

PROFILE=${1:?usage: gcp-llama-setup.sh <gemma4-26b|qwen4|devstral24|qwen3-coder|inkling-iq3s|inkling-q4kxl|qwen38>}
IMAGE="ghcr.io/ggml-org/llama.cpp:server-cuda"
MODELS_DIR="/mnt/disks/models"
mkdir -p "$MODELS_DIR"

if ! command -v docker >/dev/null 2>&1; then
  echo "Installing docker.io and configuring NVIDIA container runtime ..."
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq docker.io curl >/dev/null
  nvidia-ctk runtime configure --runtime=docker
  systemctl enable --now docker
  systemctl restart docker
fi

fetch() {
  local fname=$1 url=$2 sha=${3:-}
  local dst="$MODELS_DIR/$fname"
  if [[ ! -f "$dst.ok" ]]; then
    echo "Downloading $fname ..."
    curl -fSL -C - -o "$dst" "$url"
    if [[ -n "$sha" ]]; then
      echo "$sha  $dst" | sha256sum -c -
    fi
    touch "$dst.ok"
  fi
}

EXTRA_ARGS=()
case "$PROFILE" in
  gemma4-26b)
    MODEL="gemma-4-26B-A4B-it-UD-Q4_K_XL.gguf"
    fetch "$MODEL" "https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF/resolve/main/$MODEL"
    EXTRA_ARGS=(
      -m "/models/$MODEL" --no-mmproj --cache-type-k q8_0 --cache-type-v q8_0 -c 131072
      --spec-type ngram-mod --alias gemma4-26b-131k-low --reasoning-budget 4000
      --temp 1.0 --top-p 0.95 --top-k 64 --min-p 0.0
    )
    ;;
  qwen4)
    M1="Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf"
    M2="Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf"
    BASE="https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/resolve/85a51187d937d87d799be9a10fa30732ee31432c/UD-IQ4_XS"
    fetch "$M1" "$BASE/$M1"
    fetch "$M2" "$BASE/$M2"
    EXTRA_ARGS=(
      -m "/models/$M1" --no-mmproj --load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU
      --cache-type-k q8_0 --cache-type-v q8_0 -c 98304 -ub 512
      --spec-type draft-mtp,ngram-mod --spec-draft-n-max 2 --spec-draft-n-ubatch 64
      --alias qwen4-35b-a3b-iq4xs-96k-low --reasoning-effort low
      --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0
    )
    ;;
  devstral24)
    MODEL="Devstral-Small-2-24B-Instruct-2512-UD-Q4_K_XL.gguf"
    fetch "$MODEL" "https://huggingface.co/unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF/resolve/main/$MODEL"
    EXTRA_ARGS=(
      -m "/models/$MODEL" --no-mmproj --cache-type-k q8_0 --cache-type-v q8_0 -c 65536
      --spec-type ngram-mod --alias devstral-small-2-24b-64k --temp 0.15
    )
    ;;
  qwen3-coder)
    MODEL="Qwen3-Coder-30B-A3B-Instruct-UD-Q4_K_XL.gguf"
    fetch "$MODEL" "https://huggingface.co/unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF/resolve/main/$MODEL"
    EXTRA_ARGS=(
      -m "/models/$MODEL" --cache-type-k q8_0 --cache-type-v q8_0 -c 65536
      --spec-type ngram-mod --alias qwen3-coder-30b-64k-llamacpp
      --temp 0.7 --top-k 20 --top-p 0.8 --repeat-penalty 1.05
    )
    ;;
  inkling-iq3s)
    MODEL="Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf"
    DRAFT="Inkling-2-Mini-DFlash2-Q4_K_M.gguf"
    fetch "$MODEL" "https://huggingface.co/ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF/resolve/f0da1097633dd7c2f5733e4077cff861be122245/$MODEL" \
      "8a3515374c3cd9b65a1677b17e805bb1e32df8e98756e5f0d2fe1837d62aa4cb"
    fetch "$DRAFT" "https://huggingface.co/na0x2c6/Inkling-2-Mini-DFlash2-GGUF/resolve/e12c9c89cf07a2e063a7a95cc753165c662976d1/$DRAFT" \
      "f98480a6cbfedb7e10edf4821e380b5764ab53951858ea685c69533f782df21a"
    EXTRA_ARGS=(
      -m "/models/$MODEL" --model-draft "/models/$DRAFT" --no-mmproj -c 131072
      --spec-type draft-dflash2 --spec-draft-n-max 7
      --alias inkling-2-mini-iq3s-131k-low --reasoning-budget 4000 --reasoning-effort low
      --temp 1.0 --top-p 1.0 --top-k 0 --min-p 0.0
    )
    ;;
  inkling-q4kxl)
    MODEL="Inkling-2-Mini-UD-Q4_K_XL.gguf"
    DRAFT="Inkling-2-Mini-DFlash2-Q4_K_M.gguf"
    fetch "$MODEL" "https://huggingface.co/unsloth/Inkling-2-Mini-GGUF/resolve/8078d149286eec7193795413b9e0643da6d11fa1/$MODEL" \
      "e64276656f072e9b2197a61723667cbdb71da66a716ffd966e572c21088f3cd3"
    fetch "$DRAFT" "https://huggingface.co/na0x2c6/Inkling-2-Mini-DFlash2-GGUF/resolve/e12c9c89cf07a2e063a7a95cc753165c662976d1/$DRAFT" \
      "f98480a6cbfedb7e10edf4821e380b5764ab53951858ea685c69533f782df21a"
    EXTRA_ARGS=(
      -m "/models/$MODEL" --model-draft "/models/$DRAFT" --no-mmproj
      --cache-type-k q8_0 --cache-type-v q8_0 -c 98304
      --spec-type draft-dflash2 --spec-draft-n-max 7 --spec-draft-n-ubatch 64
      --alias inkling-2-mini-q4kxl-96k-low --reasoning-budget 4000 --reasoning-effort low
      --temp 1.0 --top-p 1.0 --top-k 0 --min-p 0.0
    )
    ;;
  qwen38)
    MODEL="Qwen3.8-27B-UD-Q4_K_XL.gguf"
    fetch "$MODEL" "https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/resolve/ce331efc48d5722b4b8041f72793e530eae18d9b/$MODEL" \
      "2a5f3565f39cf885103da591182c1266da64745737b42b452fd3e675369f1211"
    EXTRA_ARGS=(
      -m "/models/$MODEL" --no-mmproj --cache-type-k q8_0 --cache-type-v q8_0 -c 98304
      --spec-type draft-mtp,ngram-mod --spec-draft-n-max 2 --spec-draft-n-ubatch 64
      --alias qwen3.8-27b-q4kxl-96k-low --reasoning-budget 4000 --reasoning-effort low
      --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0
    )
    ;;
  *)
    echo "Unknown profile: $PROFILE" >&2
    exit 1
    ;;
esac

docker pull "$IMAGE"
docker rm -f llama-bench >/dev/null 2>&1 || true
docker run -d --name llama-bench --restart unless-stopped --gpus all \
  -p 127.0.0.1:8081:8080 \
  -v "$MODELS_DIR:/models:ro" \
  "$IMAGE" \
  --host 0.0.0.0 --port 8080 --offline --no-webui \
  -ngl 99 -np 1 -ub 1024 -fa on --jinja "${EXTRA_ARGS[@]}"

echo "Waiting for llama-bench (/health) ..."
for i in $(seq 1 120); do
  if curl -fsS -m 3 http://127.0.0.1:8081/health | grep -q ok; then
    echo "READY: $PROFILE on 127.0.0.1:8081"
    exit 0
  fi
  sleep 2
done
echo "FAILED: llama-bench did not become healthy" >&2
docker logs --tail 40 llama-bench >&2
exit 1
