#!/bin/sh
set -e

echo "[inference] ========================================================"
echo "[inference] Edge Impulse Pineapple Disease Inference Container"
echo "[inference] Target classes: Fusarium | Healthy | Leaf Blight | Mealybug Wilt"
echo "[inference] ========================================================"

MODEL_FILE="${EDGE_IMPULSE_MODEL_FILE:-/models/pineapple_disease.eim}"

# 1. Offline Mode: If an offline compiled .eim model is present, run directly
if [ -f "$MODEL_FILE" ] && [ -s "$MODEL_FILE" ]; then
    echo "[inference] Found pre-packaged/cached model at $MODEL_FILE. Running offline..."
    chmod +x "$MODEL_FILE"
    exec node /app/linux/node/build/cli/linux/runner.js --model-file "$MODEL_FILE" --run-http-server 1337 --silent
fi

# 2. Online Mode: If EDGE_IMPULSE_API_KEY is supplied, fetch model from Edge Impulse Cloud
if [ -n "$EDGE_IMPULSE_API_KEY" ]; then
    echo "[inference] EDGE_IMPULSE_API_KEY is configured. Connecting to Edge Impulse Studio..."
    
    # Attempt to cache model locally if volume is writable
    if [ -w "/models" ]; then
        echo "[inference] Downloading model to $MODEL_FILE for offline persistence..."
        node /app/linux/node/build/cli/linux/runner.js --api-key "$EDGE_IMPULSE_API_KEY" --quantized --download "$MODEL_FILE" --silent || true
        if [ -f "$MODEL_FILE" ] && [ -s "$MODEL_FILE" ]; then
            chmod +x "$MODEL_FILE"
            echo "[inference] Model download successful. Launching offline runner..."
            exec node /app/linux/node/build/cli/linux/runner.js --model-file "$MODEL_FILE" --run-http-server 1337 --silent
        fi
    fi

    echo "[inference] Launching live runner with API key..."
    exec node /app/linux/node/build/cli/linux/runner.js --api-key "$EDGE_IMPULSE_API_KEY" --quantized --run-http-server 1337 --silent
fi

# 3. Missing configuration error
echo "[inference] [ERROR] Neither local model ($MODEL_FILE) nor EDGE_IMPULSE_API_KEY is available."
echo "[inference] [ERROR] Please configure EDGE_IMPULSE_API_KEY in .env or place $MODEL_FILE in ./models"
exit 1
