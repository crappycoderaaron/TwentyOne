import os
from pathlib import Path

MODELS_DIR    = Path("/models")
WORKSPACE_DIR = Path(os.environ.get("WORKSPACE_DIR", "/app/workspace"))

CHAT_MODEL    = MODELS_DIR / os.environ.get("CHAT_MODEL",   "Qwen2.5-Coder-14B-Instruct-Q4_K_M.gguf")
EMBED_MODEL   = MODELS_DIR / os.environ.get("EMBED_MODEL",  "nomic-embed-text-v1.5.Q8_0.gguf")
VISION_MODEL  = MODELS_DIR / os.environ.get("VISION_MODEL", "Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf")
VISION_MMPROJ = MODELS_DIR / os.environ.get("VISION_MMPROJ","mmproj-Qwen2.5-VL-7B-Instruct-f16.gguf")

CHAT_GPU_LAYERS   = int(os.environ.get("CHAT_GPU_LAYERS",   35))
EMBED_GPU_LAYERS  = int(os.environ.get("EMBED_GPU_LAYERS",  99))
VISION_GPU_LAYERS = int(os.environ.get("VISION_GPU_LAYERS", 28))

CHAT_CTX  = int(os.environ.get("CHAT_CTX",  8192))
EMBED_CTX = int(os.environ.get("EMBED_CTX", 2048))

CHROMA_HOST = os.environ.get("CHROMA_HOST", "chromadb")
CHROMA_PORT = int(os.environ.get("CHROMA_PORT", 8000))

HEAVY_KEYWORDS = [
    "explain in detail", "architecture", "design pattern", "deep dive",
    "why does", "root cause", "walk me through", "comprehensive",
    "step by step", "trace through", "in depth", "analyze", "create project",
    "build a", "scaffold", "generate project",
]