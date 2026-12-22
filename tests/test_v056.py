"""Lightweight profile, process lifecycle, guarded preview and QSV fallback."""
import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from engine import resources as r, video, model_catalog
from engine.worker_client import run_worker

class ResourceTests(unittest.TestCase):
    def test_hardware_tiers(self):
        for ram,free,cores,name,w,f,preview in [(4,2.5,4,"eco",2,2,480),(8,5,8,"balanced",4,3,540),(16,12,12,"performance",6,4,0)]:
            p=r.choose_profile(int(ram*r.GIB),int(free*r.GIB),cores)
            self.assertEqual((p.name,p.whisper_threads,p.ffmpeg_threads,p.preview_width),(name,w,f,preview))
        self.assertEqual(r.choose_profile(16*r.GIB,r.GIB,12,"performance").name,"eco")
        self.assertEqual(r.choose_profile(8*r.GIB,5*r.GIB,1).ffmpeg_threads,1)
    def test_memory_guard(self):
        with patch.object(r,"memory_bytes",return_value=(4*r.GIB,600*r.MIB)):
            with self.assertRaisesRegex(RuntimeError,"RAM tersedia"):r.guard("small-id")
            r.guard("prepare")
        with patch.object(r,"memory_bytes",return_value=(None,None)):self.assertIsNone(r.guard("render"))
    def test_override_capped(self):
        with patch.object(r,"profile",return_value=r.Profile("eco",2,2,480,True)),patch.dict(os.environ,{"AAS_FFMPEG_THREADS":"99"}):
            self.assertEqual(r.ffmpeg_threads(),"2")
    def test_default_model(self):
        self.assertEqual(model_catalog.DEFAULT_MODEL,"small-id")
        self.assertIn("base",model_catalog.MODELS_CATALOG)
    def test_worker_stream_and_reap(self):
        import sys
        code='import json,sys; r=json.load(sys.stdin); print("AAS:"+json.dumps({"kind":"progress","value":0.3,"message":"test"})); print("AAS:"+json.dumps({"kind":"result","value":[r["x"]]}))'
        progress=[]
        self.assertEqual(run_worker({"x":12},lambda p,m:progress.append((p,m)),[sys.executable,"-c",code]),[12])
        self.assertEqual(progress,[(.3,"test")])
        with self.assertRaisesRegex(RuntimeError,"Worker AI gagal"):
            run_worker({},command=[sys.executable,"-c",'import sys;sys.exit(7)'])
    def test_qsv_probe_and_fallback(self):
        args=["-i","in.mp4","-c:v","libx264","-threads","2","-preset","veryfast","-crf","20","-pix_fmt","yuv420p","out.mp4"]
        with patch.dict(os.environ,{"AAS_ENCODER":"qsv"}),patch.object(video,"qsv_available",return_value=True),patch.object(video,"binary",return_value="ffmpeg"),patch.object(video,"_run_ffmpeg",side_effect=[RuntimeError("driver"),None]) as run:
            video.run_ffmpeg(args,Path("."),1,label="Rendering final")
            self.assertIn("h264_qsv",run.call_args_list[0].args[0])
            self.assertEqual(run.call_args_list[1].args[0],args)
        with patch.dict(os.environ,{"AAS_ENCODER":"auto"}),patch.object(video,"_run_ffmpeg") as run:
            video.run_ffmpeg(args,Path("."),1,label="Rendering final")
            self.assertEqual(run.call_args.args[0],args)
    def test_preview_real_socket_free(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"AAS_ENCODER":"cpu","AAS_RESOURCE_PROFILE":"eco"}):
            root=Path(d);prepared=root/"prepared.mp4"
            subprocess.run([video.binary("ffmpeg"),"-hide_banner","-loglevel","error","-y","-f","lavfi","-i","color=c=blue:s=1080x1920:r=30:d=1.0","-f","lavfi","-i","sine=frequency=220:duration=1","-shortest","-c:v","libx264","-threads","2","-c:a","aac",str(prepared)],check=True)
            old=hashlib.sha256(prepared.read_bytes()).hexdigest()
            proxy=video.make_preview(prepared,video.duration(prepared),480)
            meta=video.probe(proxy)
            v=next(s for s in meta["streams"] if s["codec_type"]=="video")
            self.assertEqual((v["width"],v["height"]),(480,854))
            self.assertAlmostEqual(video.duration(proxy),video.duration(prepared),delta=.20)
            self.assertEqual(hashlib.sha256(prepared.read_bytes()).hexdigest(),old)
            self.assertEqual(video.get_preview(prepared,480),proxy)
            self.assertEqual(video.get_preview(prepared,0),prepared)
            proxy.unlink();self.assertEqual(video.get_preview(prepared,480),prepared)
if __name__=="__main__":unittest.main()
