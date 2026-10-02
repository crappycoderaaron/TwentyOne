#!/bin/bash
# Runs inside the downloader container.
# Downloads all required GGUF model files into the /models volume.
# Called by docker-compose.yml downloader service.

set -e

pip install huggingface-hub -q --root-user-action=ignore

echo "=== Downloading embedding model (~274MB) ==="
python -c "
from huggingface_hub import hf_hub_download
import os
hf_hub_download(
    repo_id='nomic-ai/nomic-embed-text-v1.5-GGUF',
    filename='nomic-embed-text-v1.5.Q8_0.gguf',
    local_dir='/models',
    token=os.environ.get('HF_TOKEN')
)
print('Embedding model done.')
"

echo "=== Downloading chat model (~9GB, please wait) ==="
python -c "
from huggingface_hub import hf_hub_download
import os
chat_model = os.environ.get('CHAT_MODEL', 'Qwen2.5-Coder-14B-Instruct-Q3_K_M.gguf')
hf_hub_download(
    repo_id='bartowski/Qwen2.5-Coder-14B-Instruct-GGUF',
    filename=chat_model,
    local_dir='/models',
    token=os.environ.get('HF_TOKEN')
)
print('Chat model done.')
"

echo "=== All models downloaded ==="
ls -lh /models/