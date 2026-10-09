from unittest.mock import MagicMock

import pytest

import src.models as models


@pytest.fixture(autouse=True)
def fresh_models(monkeypatch):
    llama = MagicMock(name="Llama", side_effect=lambda **kw: MagicMock(kwargs=kw))
    monkeypatch.setattr(models, "Llama", llama)
    for name in ("_embed_model", "_chat_model", "_vision_model", "_active_large"):
        monkeypatch.setattr(models, name, None)
    return llama


def loaded_paths(llama):
    return [c.kwargs["model_path"] for c in llama.call_args_list]


def test_models_are_lazy_singletons(fresh_models):
    assert fresh_models.call_count == 0
    chat = models.get_chat_model()
    assert models.get_chat_model() is chat
    embed = models.get_embed_model()
    assert models.get_embed_model() is embed
    assert fresh_models.call_count == 2


def test_embed_model_is_loaded_in_embedding_mode(fresh_models):
    models.get_embed_model()
    assert fresh_models.call_args.kwargs["embedding"] is True
    assert fresh_models.call_args.kwargs["model_path"] == str(models.EMBED_MODEL)


def test_vision_model_uses_mmproj(fresh_models):
    models.get_vision_model()
    kwargs = fresh_models.call_args.kwargs
    assert kwargs["mmproj"] == str(models.VISION_MMPROJ)
    assert kwargs["chat_format"] == "qwen2-vl"


def test_chat_and_vision_swap_so_only_one_large_model_is_resident(fresh_models):
    models.get_chat_model()
    assert models._active_large == "chat"

    models.get_vision_model()
    assert models._chat_model is None
    assert models._vision_model is not None
    assert models._active_large == "vision"

    models.get_chat_model()
    assert models._vision_model is None
    assert models._chat_model is not None
    assert models._active_large == "chat"

    assert loaded_paths(fresh_models) == [
        str(models.CHAT_MODEL), str(models.VISION_MODEL), str(models.CHAT_MODEL)]


def test_embed_model_survives_swaps(fresh_models):
    embed = models.get_embed_model()
    models.get_chat_model()
    models.get_vision_model()
    models.get_chat_model()
    assert models.get_embed_model() is embed
