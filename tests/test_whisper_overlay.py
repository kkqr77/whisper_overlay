# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import whisper_overlay as wo


def _dummy_overlay():
    obj = wo.WhisperOverlay.__new__(wo.WhisperOverlay)
    obj._log = lambda *args, **kwargs: None
    return obj


def _cuda_info(ready):
    return {
        "device_count": 1 if ready else 0,
        "cuda_visible": ready,
        "cuda_ready": ready,
        "missing_libraries": [],
        "ready_group": [],
        "dll_dirs": [],
        "error": "",
    }


# ---- pure helpers ---------------------------------------------------------

@pytest.mark.parametrize("value,expected", [
    (0.93, 0.93),
    ("0.5", 0.5),
    (0.0, 0.3),
    (-5, 0.3),
    (5, 1.0),
    ("bad", 0.93),
    (None, 0.93),
])
def test_clamp_opacity(value, expected):
    assert wo.clamp_opacity(value) == pytest.approx(expected)


def test_clamp_opacity_custom_default():
    assert wo.clamp_opacity("bad", 0.8) == pytest.approx(0.8)


def test_clean_transcript():
    assert wo.clean_transcript("  привет   мир ,как дела ?\n") == "привет мир,как дела?"
    assert wo.clean_transcript("Привет , мир !  Как   дела ? ") == "Привет, мир! Как дела?"


def test_capitalize_first():
    assert wo.capitalize_first("  привет") == "Привет"
    assert wo.capitalize_first("") == ""
    assert wo.capitalize_first("   ") == ""


def test_ensure_period():
    assert wo.ensure_period("привет") == "привет."
    assert wo.ensure_period("привет!") == "привет!"
    assert wo.ensure_period("привет?  \n") == "привет?"
    assert wo.ensure_period("") == ""


# ---- models ---------------------------------------------------------------

def test_known_models_include_turbo_and_distil():
    assert "large-v3-turbo" in wo.KNOWN_MODELS
    assert "distil-large-v3" in wo.KNOWN_MODELS
    assert "whisper-1" in wo.KNOWN_MODELS


@pytest.mark.parametrize("path,expected", [
    ("models/large-v3", "large-v3"),
    ("models\\large-v3\\", "large-v3"),
    ("models/faster-whisper-large-v3-turbo", "large-v3-turbo"),
    ("models/distil-large-v3-ct2", "distil-large-v3"),
    ("models/tiny.en", "tiny.en"),
])
def test_infer_model_name_from_path(path, expected):
    assert wo._infer_model_name_from_path(path) == expected


def test_infer_model_name_falls_back_to_basename():
    assert wo._infer_model_name_from_path("models/custom-model") == "custom-model"


# ---- runtime resolution ---------------------------------------------------

def test_resolve_whisper_runtime_with_cuda(monkeypatch):
    monkeypatch.setattr(wo, "_probe_cuda_runtime", lambda: _cuda_info(True))
    assert wo.resolve_whisper_runtime("auto", "auto")[:2] == ("cuda", "float16")
    assert wo.resolve_whisper_runtime("cpu", "auto")[:2] == ("cpu", "int8")
    assert wo.resolve_whisper_runtime("auto", "float32")[:2] == ("cuda", "float32")


def test_resolve_whisper_runtime_without_cuda(monkeypatch):
    monkeypatch.setattr(wo, "_probe_cuda_runtime", lambda: _cuda_info(False))
    assert wo.resolve_whisper_runtime("auto", "auto")[:2] == ("cpu", "int8")
    assert wo.resolve_whisper_runtime("cuda", "auto")[:2] == ("cpu", "int8")
    # CUDA-only compute types are mapped to CPU-friendly ones.
    assert wo.resolve_whisper_runtime("auto", "float16")[:2] == ("cpu", "float32")
    assert wo.resolve_whisper_runtime("auto", "int8_float16")[:2] == ("cpu", "int8")
    assert wo.resolve_whisper_runtime("auto", "int8_bfloat16")[:2] == ("cpu", "int8")
    assert wo.resolve_whisper_runtime("auto", "float32")[:2] == ("cpu", "float32")


def test_runtime_fallback():
    obj = _dummy_overlay()
    err = RuntimeError("cudnn missing")
    assert obj._get_runtime_fallback(err, "cuda", "float16") == ("cpu", "int8")
    assert obj._get_runtime_fallback(err, "cuda", "float32") == ("cpu", "float32")
    assert obj._get_runtime_fallback(RuntimeError("out of memory"), "cuda", "float16") is None
    assert obj._get_runtime_fallback(err, "cpu", "int8") is None


# ---- backend selection ----------------------------------------------------

def test_choose_backend_prefers_local_for_default_endpoint():
    obj = _dummy_overlay()
    obj.cfg = {"backend": "auto", "endpoint": wo.DEFAULT_CFG["endpoint"]}
    obj._endpoint_down = False
    obj._can_use_local = lambda: True
    assert obj._choose_backend() == "local"
    assert obj._should_prefer_local() is True


def test_choose_backend_custom_endpoint_uses_api_then_falls_back_to_local():
    obj = _dummy_overlay()
    obj.cfg = {"backend": "auto", "endpoint": "http://example.test/v1/audio/transcriptions"}
    obj._endpoint_down = False
    obj._can_use_local = lambda: True
    assert obj._choose_backend() == "api"
    obj._endpoint_down = True
    assert obj._choose_backend() == "local"


def test_choose_backend_explicit_modes():
    obj = _dummy_overlay()
    obj._endpoint_down = False
    obj._can_use_local = lambda: False
    obj.cfg = {"backend": "local", "endpoint": "x"}
    assert obj._choose_backend() == "local"
    obj.cfg = {"backend": "endpoint", "endpoint": "x"}
    assert obj._choose_backend() == "api"


# ---- audio snapshot -------------------------------------------------------

def test_build_recent_snapshot_takes_tail():
    obj = _dummy_overlay()
    obj.cfg = {"samplerate": 10}
    obj.audio_data = [np.full(15, i, dtype=np.float32) for i in range(5)]  # 7.5 s total
    snapshot = obj._build_recent_snapshot(2)  # target = 20 frames
    assert [int(chunk[0]) for chunk in snapshot] == [3, 4]
    assert sum(len(chunk) for chunk in snapshot) == 30


def test_build_recent_snapshot_short_audio_returns_everything():
    obj = _dummy_overlay()
    obj.cfg = {"samplerate": 10}
    obj.audio_data = [np.zeros(4, dtype=np.float32), np.ones(3, dtype=np.float32)]
    snapshot = obj._build_recent_snapshot(8)
    assert sum(len(chunk) for chunk in snapshot) == 7


def test_build_recent_snapshot_zero_context():
    obj = _dummy_overlay()
    obj.cfg = {"samplerate": 10}
    obj.audio_data = [np.zeros(5, dtype=np.float32)]
    snapshot = obj._build_recent_snapshot(0)
    assert sum(len(chunk) for chunk in snapshot) == 5


# ---- config ---------------------------------------------------------------

def test_load_cfg_defaults_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(wo, "CFG_PATH", str(tmp_path / "missing.json"))
    monkeypatch.setattr(wo, "_list_local_models", lambda: [])
    cfg = wo.load_cfg()
    assert cfg["backend"] == "auto"
    assert cfg["endpoint_timeout_sec"] == wo.DEFAULT_CFG["endpoint_timeout_sec"]
    assert cfg is not wo.DEFAULT_CFG


def test_load_cfg_migrates_legacy_cpu_settings(tmp_path, monkeypatch):
    cfg_path = tmp_path / "cfg.json"
    monkeypatch.setattr(wo, "CFG_PATH", str(cfg_path))
    monkeypatch.setattr(wo, "_list_local_models", lambda: [])
    cfg_path.write_text(
        json.dumps({"device": "cpu", "compute_type": "int8", "backend": "auto"}),
        encoding="utf-8",
    )
    cfg = wo.load_cfg()
    assert cfg["device"] == "auto"
    assert cfg["compute_type"] == "auto"
    assert cfg["model"] == wo.DEFAULT_CFG["model"]
    saved = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert saved["device"] == "auto"
    assert saved["partial_context_sec"] == wo.DEFAULT_CFG["partial_context_sec"]


def test_load_cfg_switches_to_local_model_when_present(tmp_path, monkeypatch):
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps({"model": "tiny"}), encoding="utf-8")
    monkeypatch.setattr(wo, "CFG_PATH", str(cfg_path))
    monkeypatch.setattr(
        wo,
        "_list_local_models",
        lambda: [{"name": "large-v3-turbo", "path": "models/turbo"}],
    )
    cfg = wo.load_cfg()
    assert cfg["model"] == "large-v3-turbo"


def test_load_cfg_keeps_model_alias_when_local_model_present(tmp_path, monkeypatch):
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps({"model": "whisper-1"}), encoding="utf-8")
    monkeypatch.setattr(wo, "CFG_PATH", str(cfg_path))
    monkeypatch.setattr(
        wo,
        "_list_local_models",
        lambda: [{"name": "large-v3", "path": "models/large-v3"}],
    )
    cfg = wo.load_cfg()
    assert cfg["model"] == "whisper-1"


def test_save_cfg_strips_private_keys(tmp_path, monkeypatch):
    cfg_path = tmp_path / "cfg.json"
    monkeypatch.setattr(wo, "CFG_PATH", str(cfg_path))
    cfg = dict(wo.DEFAULT_CFG)
    cfg["_runtime_device"] = "cuda"
    cfg["_runtime_compute_type"] = "float16"
    wo.save_cfg(cfg)
    saved = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert "_runtime_device" not in saved
    assert "_runtime_compute_type" not in saved
    assert saved["hotkey"] == wo.DEFAULT_CFG["hotkey"]
    assert saved["model"] == wo.DEFAULT_CFG["model"]


# ---- mouse button & snippets settings -------------------------------------

def test_mouse_button_helpers():
    assert wo.mouse_button_label("x1") == "M4 (назад)"
    assert wo.mouse_button_label("x2") == "M5 (вперёд)"
    assert wo.mouse_button_label("middle") == "средняя (колесо)"
    assert wo.mouse_button_label("none") == "выкл"
    assert wo.mouse_button_label("") == "выкл"
    assert wo.mouse_button_label("custom") == "custom"
    assert wo.mouse_button_name("x1") == "x1"

    class FakeButton:
        name = "X2"

    assert wo.mouse_button_name(FakeButton()) == "x2"


def test_mouse_button_bindable_set():
    assert wo.BINDABLE_MOUSE_BUTTONS == ("x1", "x2", "middle")
    assert "left" not in wo.BINDABLE_MOUSE_BUTTONS
    assert "right" not in wo.BINDABLE_MOUSE_BUTTONS


def test_default_cfg_has_mouse_and_snippets_settings():
    assert wo.DEFAULT_CFG["mouse_button"] == "x1"
    assert wo.DEFAULT_CFG["show_snippets"] is True


def test_load_cfg_adds_mouse_and_snippets_defaults(tmp_path, monkeypatch):
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(
        json.dumps({"model": "large-v3", "hotkey": "ctrl+shift+r"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(wo, "CFG_PATH", str(cfg_path))
    monkeypatch.setattr(wo, "_list_local_models", lambda: [])
    cfg = wo.load_cfg()
    assert cfg["mouse_button"] == "x1"
    assert cfg["show_snippets"] is True


def test_load_cfg_preserves_custom_mouse_and_snippets_settings(tmp_path, monkeypatch):
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(
        json.dumps({"model": "large-v3", "mouse_button": "x2", "show_snippets": False}),
        encoding="utf-8",
    )
    monkeypatch.setattr(wo, "CFG_PATH", str(cfg_path))
    monkeypatch.setattr(wo, "_list_local_models", lambda: [])
    cfg = wo.load_cfg()
    assert cfg["mouse_button"] == "x2"
    assert cfg["show_snippets"] is False
