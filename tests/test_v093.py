"""First-run setup decision paths without downloading real models or wheels."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from engine.model_catalog import model_path
from tools import first_run_setup as setup
from tools.git_update import idle_lock, Failure

ROOT = Path(__file__).resolve().parents[1]


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.dist = self.root / "frontend/dist"
        (self.dist / "assets").mkdir(parents=True)
        (self.dist / "index.html").write_text('<script src="/assets/app.js"></script><link href="/assets/app.css">')
        (self.dist / "assets/app.js").write_bytes(b"app")
        (self.dist / "assets/app.css").write_bytes(b"css")
        shutil.copyfile(ROOT / ".env.example", self.root / ".env.example")
        self.python = self.root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        self.models = self.root / "custom-data/models"
        self.calls = []
        self.deps = False
        self.download_failure = False
        self.build_failure = False
        self.missing_filter = False
        env = patch.dict(os.environ, {"AAS_DATA_DIR": str(self.root / "custom-data"), "AAS_PORT": "0"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        runner = patch.object(setup, "run", side_effect=self.fake_run)
        runner.start()
        self.addCleanup(runner.stop)
        which = patch.object(setup.shutil, "which", side_effect=lambda name: name if name in ("ffmpeg", "ffprobe") else None)
        self.which = which.start()
        self.addCleanup(which.stop)

    def fake_run(self, args, root, **kwargs):
        args = [str(a) for a in args]
        self.calls.append(args)
        status, output = 0, ""
        if args[-1] == "-filters":
            output = " ... ass V->V Render ASS" if not self.missing_filter else " .. overlay V->V"
        elif args[-1] == "-encoders":
            output = " V....D libx264 H.264"
        elif args[1:3] == ["-m", "venv"]:
            self.python.parent.mkdir(parents=True)
            self.python.write_bytes(b"python")
        elif "--check-deps" in args:
            status = 0 if self.deps else 1
        elif args[1:4] == ["-m", "pip", "install"]:
            self.deps = True
        elif "engine.download_model" in args:
            self.assertEqual(kwargs["env"]["AAS_MODELS_DIR"], str(self.models))
            self.assertNotIn("HF_HUB_OFFLINE", kwargs["env"])
            self.assertNotIn("TRANSFORMERS_OFFLINE", kwargs["env"])
            if self.download_failure:
                status = 1
            else:
                target = model_path(self.models, "small-id")
                target.mkdir(parents=True, exist_ok=True)
                for name in ("model.bin", "config.json", "tokenizer.json"):
                    (target / name).write_bytes(b"model fixture")
        elif "--outDir" in " ".join(args):
            if self.build_failure:
                status = 1
            else:
                relative = " ".join(args).split("--outDir ")[1].split()[0]
                dist = (Path(root) / relative).resolve()
                (dist / "assets").mkdir(parents=True)
                (dist / "assets/new.js").write_bytes(b"new js")
                (dist / "assets/new.css").write_bytes(b"new css")
                (dist / "index.html").write_text('<script src="/assets/new.js"></script><link href="/assets/new.css">')
        return subprocess.CompletedProcess(args, status, output)

    def snapshot_dist(self):
        return {p.relative_to(self.dist): p.read_bytes() for p in self.dist.rglob("*") if p.is_file()}

    def test_standard_fresh_and_repeat_preserve_everything_without_node(self):
        before = self.snapshot_dist()
        with patch.dict(os.environ, {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}):
            setup.setup(self.root)
        self.assertEqual(before, self.snapshot_dist())
        self.assertTrue(self.python.is_file())
        self.assertEqual((self.root / ".env.aas").read_bytes(), (self.root / ".env.example").read_bytes())
        self.assertEqual(sum("install" in args for args in self.calls), 1)
        self.assertEqual(sum("engine.download_model" in args for args in self.calls), 1)
        self.assertNotIn("node", [call.args[0] for call in self.which.call_args_list])
        sentinels = {".env.aas": b"AAS_PORT=0\nAAS_ACCESS_MODE=lan\n", "projects/p/original.mp4": b"video",
                     "studio.sqlite3": b"database", "output/render.mp4": b"output",
                     "patch_backups/old/backup": b"backup", "frontend/node_modules/local": b"node",
                     "custom-data/models/faster-whisper-small-id/ct2-int8/model.bin": b"existing model"}
        for name, data in sentinels.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.calls.clear()
        setup.setup(self.root)
        for name, data in sentinels.items():
            self.assertEqual((self.root / name).read_bytes(), data)
        self.assertEqual(before, self.snapshot_dist())
        self.assertFalse(any("install" in args or "venv" in args or "engine.download_model" in args for args in self.calls))

    def test_missing_dist_fails_before_install(self):
        (self.dist / "assets/app.js").unlink()
        with self.assertRaisesRegex(setup.SetupError, "Production frontend"):
            setup.setup(self.root)
        self.assertFalse((self.root / ".venv").exists())

    def test_missing_ffmpeg_feature_fails_before_install(self):
        self.missing_filter = True
        with self.assertRaisesRegex(setup.SetupError, "ass"):
            setup.setup(self.root)
        self.assertFalse((self.root / ".venv").exists())

    def test_incomplete_venv_untouched(self):
        folder = self.root / ".venv"
        folder.mkdir()
        (folder / "sentinel").write_bytes(b"do not delete")
        with self.assertRaisesRegex(setup.SetupError, "tidak lengkap"):
            setup.setup(self.root)
        self.assertEqual((folder / "sentinel").read_bytes(), b"do not delete")

    def test_download_retry_and_existing_config(self):
        self.download_failure = True
        config = self.root / ".env.aas"
        config.write_bytes(b"AAS_PORT=0\n")
        with self.assertRaisesRegex(setup.SetupError, "Download model gagal"):
            setup.setup(self.root)
        self.calls.clear()
        self.download_failure = False
        setup.setup(self.root)
        self.assertFalse(any("install" in args for args in self.calls))
        self.assertEqual(config.read_bytes(), b"AAS_PORT=0\n")

    def test_model_path_override(self):
        self.models = self.root / "custom-models"
        with patch.dict(os.environ, {"AAS_MODELS_DIR": "custom-models"}):
            setup.setup(self.root)
        self.assertTrue((model_path(self.models, "small-id") / "model.bin").is_file())

    def test_dev_build_stages_and_retains_assets(self):
        self.which.side_effect = lambda name: name
        before = self.snapshot_dist()
        setup.setup(self.root, dev=True)
        self.assertTrue(any("npm" in " ".join(args) and "ci" in " ".join(args) for args in self.calls))
        self.assertIn("new.js", (self.dist / "index.html").read_text())
        for name, data in before.items():
            if name.name != "index.html":
                self.assertEqual((self.dist / name).read_bytes(), data)

    def test_failed_dev_build_preserves_dist(self):
        self.which.side_effect = lambda name: name
        before = self.snapshot_dist()
        self.build_failure = True
        with self.assertRaisesRegex(setup.SetupError, "Build frontend gagal"):
            setup.setup(self.root, dev=True)
        self.assertEqual(before, self.snapshot_dist())

    def test_running_studio_refuses_setup(self):
        with idle_lock(self.root):
            with self.assertRaises(Failure):
                setup.setup(self.root)
        self.assertFalse((self.root / ".venv").exists())


class DependencyTests(unittest.TestCase):
    def test_transitive_and_optional_dependencies(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            reqs = Path(tmp) / "requirements.txt"
            reqs.write_text('core>=1,<2\n')
            packages = {"core": SimpleNamespace(version="1.1", requires=['child>=2', 'optional; extra == "other"']),
                        "child": SimpleNamespace(version="2.0", requires=[])}
            def distribution(name):
                if name in packages:
                    return packages[name]
                raise setup.metadata.PackageNotFoundError(name)
            with patch.object(setup.metadata, "distribution", distribution):
                self.assertTrue(setup.requirements_satisfied(reqs))
                packages["child"].version = "1.0"
                self.assertFalse(setup.requirements_satisfied(reqs))
                packages["child"].version = "2.0"
                reqs.write_text("core[other]>=1,<2")
                self.assertFalse(setup.requirements_satisfied(reqs))

if __name__ == "__main__":
    unittest.main()
