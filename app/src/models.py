"""
Loads GGUF models directly into this process via llama-cpp-python.
No server. No HTTP round-trips. Direct GPU inference.

Memory strategy for limited VRAM:
  Embed: always loaded (tiny)
  Chat and Vision: swap on demand — only one large model at a time
"""
from llama_cpp import Llama
from src.config import (
    CHAT_MODEL, EMBED_MODEL, VISION_MODEL, VISION_MMPROJ,
    CHAT_GPU_LAYERS, EMBED_GPU_LAYERS, VISION_GPU_LAYERS,
    CHAT_CTX, EMBED_CTX,
)

_embed_model:  Llama | None = None
_chat_model:   Llama | None = None
_vision_model: Llama | None = None
_active_large = None


def get_embed_model() -> Llama:
    global _embed_model
    if _embed_model is None:
        print(f"[models] Loading embed: {EMBED_MODEL.name}")
        _embed_model = Llama(
            model_path=str(EMBED_MODEL),
            n_gpu_layers=EMBED_GPU_LAYERS,
            n_ctx=EMBED_CTX,
            embedding=True,
            verbose=False,
        )
    return _embed_model


def get_chat_model() -> Llama:
    global _chat_model, _vision_model, _active_large
    if _active_large == "vision" and _vision_model is not None:
        print("[models] Swapping vision → chat")
        del _vision_model
        _vision_model = None
        _active_large = None
    if _chat_model is None:
        print(f"[models] Loading chat: {CHAT_MODEL.name}")
        _chat_model = Llama(
            model_path=str(CHAT_MODEL),
            n_gpu_layers=CHAT_GPU_LAYERS,
            n_ctx=CHAT_CTX,
            verbose=False,
        )
        _active_large = "chat"
    return _chat_model


def get_vision_model() -> Llama:
    global _vision_model, _chat_model, _active_large
    if _active_large == "chat" and _chat_model is not None:
        print("[models] Swapping chat → vision")
        del _chat_model
        _chat_model = None
        _active_large = None
    if _vision_model is None:
        print(f"[models] Loading vision: {VISION_MODEL.name}")
        _vision_model = Llama(
            model_path=str(VISION_MODEL),
            n_gpu_layers=VISION_GPU_LAYERS,
            n_ctx=CHAT_CTX,
            chat_format="qwen2-vl",
            mmproj=str(VISION_MMPROJ),
            verbose=False,
        )
        _active_large = "vision"
    return _vision_model