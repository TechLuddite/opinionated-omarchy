#!/bin/bash
# The start script of the RunPod template `llama-3090`, which holds a base64 copy of this file in
# its start command. Editing this file changes nothing until the template is saved again.
# Runs once per pod start, in the background. Builds llama.cpp b12864, fetches Inkling 2 Mini
# IQ3_S, checks its sha256 and serves it on the pod's loopback, port 8081, with no API key.
# Reach it over an ssh tunnel. Progress: /workspace/setup.log. Result: /workspace/READY or FAILED.
W=/workspace; B=$W/llama-b12864; G=$W/models/Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf
SHA=8a3515374c3cd9b65a1677b17e805bb1e32df8e98756e5f0d2fe1837d62aa4cb
URL=https://huggingface.co/ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF/resolve/f0da1097633dd7c2f5733e4077cff861be122245/Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf
say() { echo "$(date -u +%H:%M:%S) $*"; }
fail() { say "FAILED: $*"; echo "$*" > $W/FAILED; exit 1; }
mkdir -p $W/models; rm -f $W/READY $W/FAILED; export PATH=/usr/local/cuda/bin:$PATH
(
  for i in 1 2 3 4 5; do
    [ -f $G.ok ] && exit 0
    curl -sS -L -C - -o $G "$URL" && echo "$SHA  $G" | sha256sum -c --quiet && touch $G.ok && exit 0
    say "download try $i did not verify"; [ $i -ge 3 ] && rm -f $G; sleep 10
  done; exit 1
) & DL=$!
if [ ! -x $B/llama-server ]; then
  say "building llama.cpp b12864"
  rm -rf /root/llama.cpp
  git clone -q --depth 1 --branch b12864 https://github.com/ggml-org/llama.cpp.git /root/llama.cpp || fail "git clone"
  cd /root/llama.cpp && cmake -B build -DGGML_CUDA=ON -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF > $W/cmake.log 2>&1 \
    && cmake --build build -j "$(nproc)" --target llama-server > $W/build.log 2>&1 || fail "build, see cmake.log and build.log"
  mkdir -p $B && cp -a build/bin/. $B/ || fail "copy binaries"
fi
say "build ready, waiting for the model"; wait $DL || fail "model download or sha256"
nginx -s stop 2>/dev/null; sleep 1; tmux kill-session -t llama 2>/dev/null
tmux new -d -s llama "LD_LIBRARY_PATH=$B $B/llama-server -m $G --host 127.0.0.1 --port 8081 -ngl 99 -np 1 -ub 1024 -fa on --jinja -c 131072 --no-mmproj --alias inkling-2-mini-iq3s-131k-low --reasoning-budget 4000 --reasoning-effort low --temp 1.0 --top-p 1.0 --top-k 0 --min-p 0.0 2>&1 | tee $W/llama.log"
for i in $(seq 1 120); do curl -s -m 3 127.0.0.1:8081/health | grep -q ok && { say "READY"; touch $W/READY; exit 0; }; sleep 3; done
fail "llama-server did not report healthy, see llama.log"
