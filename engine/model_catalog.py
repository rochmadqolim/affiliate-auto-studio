"""Whisper model allowlist. Only the downloader contacts the model hub."""
from pathlib import Path
from typing import Literal

ModelName = Literal["tiny","base","small","small-id","medium","large-v3-turbo","large-v3"]
DEFAULT_MODEL = 'small-id'
LIGHTWEIGHT_MODELS = ('small-id','base')
MODELS_CATALOG = {
    "tiny": ("Systran/faster-whisper-tiny",""),
    "base": ("Systran/faster-whisper-base",""),
    "small": ("Systran/faster-whisper-small",""),
    "small-id": ("maleo-ai/whisper-small-id","ct2-int8"),
    "medium": ("Systran/faster-whisper-medium",""),
    "large-v3": ("Systran/faster-whisper-large-v3",""),
    "large-v3-turbo": ("dropbox-dash/faster-whisper-large-v3-turbo",""),
}

def model_path(root:Path,name:str)->Path:
    if name not in MODELS_CATALOG:
        raise ValueError("Model tidak didukung.")
    _,subdir=MODELS_CATALOG[name]
    path=root/f"faster-whisper-{name}"
    return path/subdir if subdir else path

def model_ready(root:Path,name:str)->bool:
    path=model_path(root,name)
    return all((path/file).is_file() and (path/file).stat().st_size>0
               for file in ("model.bin","config.json","tokenizer.json"))
