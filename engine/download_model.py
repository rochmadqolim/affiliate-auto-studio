"""One-time explicit online download. Runtime always uses local paths."""
import argparse
import os
from pathlib import Path
from huggingface_hub import snapshot_download
from .model_catalog import MODELS_CATALOG, DEFAULT_MODEL, model_path, model_ready

def download(size:str,models_dir:Path)->Path:
    repo, subdir=MODELS_CATALOG[size]
    target=models_dir/f"faster-whisper-{size}"
    # Keep only CT2 model artifacts, not alternative .safetensors/GGML checkpoints.
    patterns=["model.bin","config.json","tokenizer.json","vocabulary.*","preprocessor_config.json"]
    if subdir:
        patterns=[f"{subdir}/{name}" for name in patterns]
    print(f"Downloading {repo} to {target}. Internet needed this one time.",flush=True)
    snapshot_download(repo_id=repo,local_dir=str(target),allow_patterns=patterns)
    if not model_ready(models_dir,size):
        raise RuntimeError("Model download is incomplete (model.bin, config.json, tokenizer.json diperlukan).")
    path=model_path(models_dir,size)
    print(f"Model ready. Offline processing is now possible.\n{path}",flush=True)
    return path

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--size",choices=list(MODELS_CATALOG),default=DEFAULT_MODEL)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    download(args.size,Path(os.environ.get("AAS_MODELS_DIR",str(root/"models"))).resolve())
