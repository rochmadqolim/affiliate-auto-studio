"""Idempotent first-run setup; production assets require no Node.js."""
from __future__ import annotations

import argparse
from importlib import metadata
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from engine.model_catalog import DEFAULT_MODEL, model_ready
from tools.git_update import Failure, idle_lock, verify_dist, verify_example_text

ROOT = Path(__file__).resolve().parents[1]
PYTHON_CHECK = "import sys; assert (3,10) <= sys.version_info[:2] <= (3,14) and sys.prefix != sys.base_prefix"
IMPORT_CHECK = "import fastapi, uvicorn, multipart, faster_whisper, huggingface_hub, httpx, PIL, numpy"


class SetupError(RuntimeError):
    pass


def say(message):
    print(message, flush=True)


def run(args, root, *, env=None, capture=False):
    return subprocess.run([str(a) for a in args], cwd=root, env=env,
                          text=True, encoding="utf-8", errors="replace",
                          stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.STDOUT if capture else None)


def require(args, root, message, **kwargs):
    result = run(args, root, **kwargs)
    if result.returncode:
        if kwargs.get("capture") and result.stdout:
            say(result.stdout.strip())
        raise SetupError(message)
    return result


def check_system(root, dev):
    for name in ("ffmpeg", "ffprobe"):
        path = shutil.which(os.environ.get(name.upper() + "_PATH") or name)
        if not path:
            raise SetupError(f"{name} tidak ditemukan. Instal FFmpeg full build, tambahkan ke PATH, lalu buka terminal baru.")
        require([path, "-version"], root, f"{name} tidak bisa dijalankan.", capture=True)
        if name == "ffmpeg":
            for option, token in (("-filters", "ass"), ("-encoders", "libx264")):
                output = require([path, "-hide_banner", option], root,
                                 f"Gagal memeriksa FFmpeg {option}.", capture=True).stdout
                if not re.search(r"(?m)^\s*\S+\s+" + token + r"\s", output):
                    raise SetupError(f"FFmpeg tidak memiliki {token}. Gunakan full build dengan libass dan libx264.")
    say("[OK] FFmpeg / ffprobe / ass / libx264")
    if dev:
        node = shutil.which("node")
        if not node or not shutil.which("npm.cmd" if os.name == "nt" else "npm"):
            raise SetupError("Mode --dev memerlukan Node.js 22 atau 24 LTS dan npm.")
        require([node, "-e", "if(Number(process.versions.node.split('.')[0])<20)process.exit(1)"],
                root, "Mode --dev memerlukan Node.js 20+ (22/24 LTS disarankan).")
        say("[OK] Node.js dan npm (developer)")
    else:
        try:
            verify_dist(root)
        except (OSError, ValueError, Failure) as exc:
            raise SetupError("Production frontend dist tidak lengkap. Pulihkan file dari release Git yang sesuai, "
                             "atau gunakan setup.bat --dev bila ingin build sendiri.") from exc
        say("[OK] Production frontend dist; Node.js/npm tidak diperlukan")


def ensure_venv(root):
    folder = root / ".venv"
    python = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    existing = folder.exists() or folder.is_symlink()
    if not existing:
        require([sys.executable, "-m", "venv", folder], root,
                "Gagal membuat .venv. Periksa Python, izin tulis dan ruang disk.")
    if not python.is_file() or run([python, "-c", PYTHON_CHECK], root, capture=True).returncode:
        raise SetupError(".venv tidak lengkap atau Python tidak kompatibel (3.10–3.14). "
                         "Pindahkan .venv ke folder cadangan secara manual sebelum mencoba lagi.")
    say("[SKIP] .venv sudah kompatibel" if existing else "[OK] .venv dibuat")
    return python


def requirements_satisfied(path):
    """Check only the requirements closure, without network or unrelated optional packages."""
    try:
        from packaging.requirements import Requirement
        from packaging.utils import canonicalize_name
    except ImportError:
        from pip._vendor.packaging.requirements import Requirement
        from pip._vendor.packaging.utils import canonicalize_name
    visited = set()

    def check(spec, active_extras=("",)):
        req = Requirement(spec)
        if req.marker and not any(req.marker.evaluate({"extra": extra}) for extra in active_extras):
            return True
        try:
            dist = metadata.distribution(req.name)
        except metadata.PackageNotFoundError:
            say(f"[INFO] Dependency belum tersedia: {req.name}")
            return False
        if not req.specifier.contains(dist.version, prereleases=True):
            say(f"[INFO] Versi dependency belum sesuai: {req.name} ({dist.version})")
            return False
        extras = frozenset(req.extras)
        key = (canonicalize_name(req.name), extras)
        if key in visited:
            return True
        visited.add(key)
        return all(check(child, ("", *extras)) for child in (dist.requires or []))

    return all(check(line.strip()) for line in path.read_text(encoding="utf-8-sig").splitlines()
               if line.strip() and not line.lstrip().startswith("#"))


def ensure_dependencies(root, python):
    if run([python, "-m", "pip", "--version"], root, capture=True).returncode:
        require([python, "-m", "ensurepip", "--upgrade"], root,
                "Gagal menyiapkan pip di .venv. Periksa instalasi Python.")
    check = [python, "-m", "tools.first_run_setup", "--check-deps"]
    result = run(check, root)
    if result.returncode not in (0, 1):
        raise SetupError("Gagal memeriksa dependency .venv. Periksa pesan di atas.")
    if result.returncode:
        say("[INFO] Memasang dependency Python yang diperlukan (internet mungkin dibutuhkan)")
        require([python, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"],
                root, "Instalasi dependency gagal. Periksa koneksi, ruang disk dan kompatibilitas wheel Python.")
        require(check, root, "Dependency belum lengkap. Periksa pesan pip.")
        say("[OK] Dependency Python terpasang")
    else:
        say("[SKIP] Semua dependency wajib sudah sesuai")
    require([python, "-c", IMPORT_CHECK], root,
            "Dependency terdeteksi tetapi gagal diimpor. Periksa pesan Python/DLL; jangan hapus project.", capture=True)


def npm_run(root, *args):
    # Only fixed arguments and generated relative paths (no user input) enter cmd.exe.
    command = ["cmd.exe", "/d", "/s", "/c", "npm " + " ".join(args)] if os.name == "nt" else ["npm", *args]
    require(command, root / "frontend", "Build frontend gagal. Periksa Node.js/npm dan koneksi.")


def build_frontend(root):
    npm_run(root, "ci", "--no-audit", "--no-fund")
    # Stage the production build first, never empty the tracked dist.
    with tempfile.TemporaryDirectory(prefix="aas-frontend-", dir=root / ".venv") as temp:
        stage = Path(temp)
        dist = stage / "frontend/dist"
        relative = "../.venv/" + stage.name + "/frontend/dist"
        npm_run(root, "run", "build", "--", "--outDir", relative, "--emptyOutDir")
        verify_dist(stage)
        target = root / "frontend/dist"
        # Publish assets first, then index. Retain old assets for existing release/update.
        files = sorted((p for p in dist.rglob("*") if p.is_file()),
                       key=lambda p: p.relative_to(dist).as_posix() == "index.html")
        for src in files:
            dst = target / src.relative_to(dist)
            if dst.is_file() and dst.read_bytes() == src.read_bytes():
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dst.parent, delete=False) as tmp:
                tmp_path = Path(tmp.name)
            try:
                shutil.copyfile(src, tmp_path)
                os.replace(tmp_path, dst)
            finally:
                tmp_path.unlink(missing_ok=True)
        verify_dist(root)
    say("[OK] Production frontend dibangun (--dev); asset release lama dipertahankan")


def ensure_model(root, python):
    data = Path(os.environ.get("AAS_DATA_DIR", str(root)))
    if not data.is_absolute():
        data = root / data
    models = Path(os.environ.get("AAS_MODELS_DIR", str(data / "models")))
    if not models.is_absolute():
        models = root / models
    models = models.resolve()
    if model_ready(models, DEFAULT_MODEL):
        say("[SKIP] Model small-id sudah siap")
        return
    say("[INFO] Download model small-id INT8 (internet diperlukan satu kali)")
    env = dict(os.environ, AAS_MODELS_DIR=str(models))
    for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"):
        env.pop(name, None)
    require([python, "-m", "engine.download_model", "--size", DEFAULT_MODEL], root,
            "Download model gagal. File lokal dipertahankan; ulangi setup setelah koneksi tersedia.", env=env)
    if not model_ready(models, DEFAULT_MODEL):
        raise SetupError("Model belum lengkap. Ulangi setup untuk melanjutkan download.")
    say("[OK] Model small-id siap")


def ensure_config(root):
    config = root / ".env.aas"
    if config.exists() or config.is_symlink():
        say("[SKIP] Konfigurasi .env.aas existing dipertahankan")
        return
    example = (root / ".env.example").read_bytes()
    verify_example_text(example.decode("utf-8-sig"))
    try:
        with config.open("xb") as file:
            file.write(example)
    except FileExistsError:
        say("[SKIP] Konfigurasi .env.aas existing dipertahankan")
    else:
        say("[OK] Konfigurasi lokal .env.aas dibuat")


def setup(root, dev=False):
    if not (3, 10) <= sys.version_info[:2] <= (3, 14):
        raise SetupError("Python 3.10–3.14 diperlukan (3.12 disarankan).")
    say("Affiliate Auto Studio v0.10.4 | " + ("Developer Setup" if dev else "Standard Setup"))
    check_system(root, dev)
    with idle_lock(root):
        # Validate local defaults before doing downloads; never reset an existing config.
        verify_example_text((root / ".env.example").read_text(encoding="utf-8-sig"))
        python = ensure_venv(root)
        ensure_dependencies(root, python)
        if dev:
            build_frontend(root)
        ensure_model(root, python)
        ensure_config(root)
    say("[OK] Setup selesai. Jalankan start.bat.")


def main():
    parser = argparse.ArgumentParser(description="Standard setup (tanpa npm) atau --dev (build frontend).")
    parser.add_argument("--dev", action="store_true", help="Install dependency frontend dan build production assets.")
    parser.add_argument("--check-deps", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.check_deps:
        try:
            return 0 if requirements_satisfied(ROOT / "requirements.txt") else 1
        except Exception as exc:
            say(f"[ERROR] Pemeriksaan dependency gagal: {exc}")
            return 2
    try:
        setup(ROOT, args.dev)
        return 0
    except (SetupError, Failure, OSError, ValueError) as exc:
        say(f"[ERROR] {exc}")
        return 1
    except KeyboardInterrupt:
        say("[INFO] Setup dihentikan. Jalankan ulang untuk melanjutkan.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
