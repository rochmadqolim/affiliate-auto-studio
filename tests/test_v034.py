"""Smart Audio & Color: real FFmpeg, API persistence, and legacy protection."""
from __future__ import annotations
import copy, hashlib, json, math, tempfile, unittest, uuid, wave
from pathlib import Path
from unittest.mock import patch
import numpy as np
from fastapi.testclient import TestClient
from tests.test_visuals import SETTINGS, TEMP, ff
from tests.test_v033 import CUES
from backend.main import app, folder, get, put, now, save_review_files, Settings, render_job, OUTPUT
from engine.smart_audio import filter_graph, SAMPLE_RATE, LIMIT
from engine.smart_color import video_filters as color_filters, state as color_state
from engine.creative import analyze, render
from engine.opening_hook import compose_direction, describe
from engine.video import duration, probe

CONFIG={**SETTINGS,"warm_grade":False,"motion":False,"auto_zoom":False}
SR=SAMPLE_RATE

def wave_file(path, signal):
    signal=np.asarray(signal)
    if signal.ndim==1:signal=np.column_stack((signal,signal))
    with wave.open(str(path),"wb") as w:
        w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR)
        w.writeframes(np.round(np.clip(signal,-1,1)*32767).astype("<i2").tobytes())

def audio_mix(root, voice, total, settings, music=None):
    audio=root/"voice.wav";wave_file(audio,voice)
    args=["-i",audio]
    if music is not None:
        path=root/"music.wav";wave_file(path,music);args+=["-i",path]
    graph,label,metadata=filter_graph("[0:a:0]",1 if music is not None else None,settings,total)
    raw=ff(*args,"-filter_complex",";".join(graph),"-map",label,"-f","f32le","-ac",2,"-ar",SR,"pipe:1")
    return np.frombuffer(raw,dtype=np.float32).reshape(-1,2)[:,0],metadata

def amplitude(signal, freq,a,b):
    x=signal[round(a*SR):round(b*SR)]
    t=np.arange(len(x))/SR
    return 2*abs(np.mean(x*np.exp(-2j*np.pi*freq*t)))

class AudioTests(unittest.TestCase):
    def test_real_ducking_fade_and_narration(self):
        total=8.;t=np.arange(int(SR*total))/SR
        voice=.24*np.sin(2*np.pi*660*t)*((t>=2)&(t<4))
        music=.5*np.sin(2*np.pi*150*t)
        with tempfile.TemporaryDirectory() as temp:
            y,meta=audio_mix(Path(temp),voice,total,{"music_volume":30},music)
        self.assertEqual(len(y),int(SR*total))
        self.assertTrue(meta["ducking"])
        level=amplitude(y,150,.8,1.2)
        duck=amplitude(y,150,2.8,3.2)
        recovery=amplitude(y,150,5.4,5.8)
        self.assertAlmostEqual(level,.15,delta=.012)
        self.assertLess(duck,level*.65)
        self.assertGreater(recovery,level*.85)
        self.assertAlmostEqual(amplitude(y,660,2.8,3.2),.24,delta=.015)
        self.assertLess(amplitude(y,150,0,.05),level*.25)
        self.assertLess(amplitude(y,150,7.94,7.99),level*.20)
        print("Measured music amplitude: normal",round(level,4),"during narration",round(duck,4),"recovered",round(recovery,4),flush=True)

    def test_limiter_no_makeup_and_short_duration(self):
        t=np.arange(SR*2)/SR
        voice=np.where(t<1,.96,.10)*np.sin(2*np.pi*400*t)
        with tempfile.TemporaryDirectory() as temp:
            y,m=audio_mix(Path(temp),voice,2.,{})
            self.assertEqual(len(y),2*SR)
            self.assertFalse(m["music_active"])
            self.assertLessEqual(float(np.abs(y).max()),LIMIT+.001)
            self.assertAlmostEqual(amplitude(y,400,1.5,1.8),.10,delta=.008)
            t=np.arange(1200)/SR
            short,_=audio_mix(Path(temp),.2*np.sin(2*np.pi*400*t),.025,{"music_volume":20},.5*np.sin(2*np.pi*150*t))
            self.assertEqual(len(short),1200)

    def test_noise_reduction_optional_with_delay_compensation(self):
        rng=np.random.default_rng(183)
        total=3.;t=np.arange(int(SR*total))/SR
        voice=rng.normal(0,.004,len(t))
        burst=rng.normal(0,.12,SR)
        voice[SR:2*SR]+=burst
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            dry,_=audio_mix(root,voice,total,{})
            wet,meta=audio_mix(root,voice,total,{"noise_reduction":True})
        self.assertTrue(meta["noise_reduction"])
        self.assertEqual(len(wet),len(dry))
        # Correlate the burst instead of relying on encoded timestamps.
        a=dry[SR:2*SR];b=wet[SR:2*SR]
        n=2**17;corr=np.fft.irfft(np.fft.rfft(b,n)*np.conj(np.fft.rfft(a,n)),n)
        lag=int(np.argmax(corr));lag=lag if lag<n//2 else lag-n
        self.assertLessEqual(abs(lag),2)
        self.assertGreater(np.corrcoef(a,b)[0,1],.92)
        # Stationary quiet noise should be attenuated, not amplify the signal.
        self.assertLess(np.std(wet[SR//3:SR*2//3]),np.std(dry[SR//3:SR*2//3]))
        print("Denoise compensated lag samples:",lag,flush=True)

class ColorTests(unittest.TestCase):
    def test_profiles_and_baked_lock(self):
        self.assertEqual(color_filters({}),[])
        self.assertTrue(color_filters({"color_treatment":"warm"}))
        self.assertTrue(color_filters({"color_treatment":"vibrant"}))
        self.assertNotEqual(color_filters({"color_treatment":"warm"}),color_filters({"color_treatment":"vibrant"}))
        self.assertEqual(color_filters({"warm_grade":True,"color_treatment":"warm"}),[])
        self.assertEqual(color_filters({"warm_grade":True,"color_treatment":"vibrant"}),[])
        self.assertTrue(color_state({"warm_grade":True})["locked"])
        self.assertFalse(Settings(product="Parfum",problem="Tidak awet").warm_grade)
        self.assertEqual(Settings(product="Parfum",problem="Tidak awet").color_treatment,"natural")

    def test_real_color_modes_and_caption_not_graded(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);src=root/"source.mp4"
            ff("-f","lavfi","-i","color=c=0x627d8b:s=1080x1920:r=30:d=2",
               "-f","lavfi","-i","sine=frequency=220:duration=2",
               "-vf","drawbox=x=100:y=150:w=300:h=300:color=0x808080:t=fill,drawbox=x=650:y=150:w=300:h=300:color=0xb05545:t=fill",
               "-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",src)
            sha=hashlib.sha256(src.read_bytes()).hexdigest()
            cues=[{"start":.2,"end":1.8,"text":"Warna asli produk","words":[]}]
            direction=analyze(cues,"Parfum","Aroma","AIDA",CONFIG["style"],2.)
            values={}
            for name,settings in (("natural",{"color_treatment":"natural"}),("warm",{"color_treatment":"warm"}),
                                  ("vibrant",{"color_treatment":"vibrant"}),("legacy",{"color_treatment":"warm","warm_grade":True})):
                path=render(src,root/name,direction,{**CONFIG,**settings},2.,None,None)
                raw=ff("-ss",.7,"-i",path,"-frames:v",1,"-f","rawvideo","-pix_fmt","rgb24","-threads","1","pipe:1")
                img=np.frombuffer(raw,np.uint8).reshape(1920,1080,3)
                neutral=img[220:350,170:300].mean(axis=(0,1))
                red=img[220:350,720:850].mean(axis=(0,1))
                # White subtitle glyphs remain white: treatment occurs below ASS.
                caption=img[1400:1800]
                white=int((caption.min(axis=2)>230).sum())
                self.assertGreater(white,50)
                values[name]=(neutral,red,white)
                self.assertAlmostEqual(duration(path),2.,delta=.07)
            n,w,v,l=(values[k] for k in ("natural","warm","vibrant","legacy"))
            self.assertGreater(w[0][0]-w[0][2],n[0][0]-n[0][2]+4)
            self.assertGreater(v[1][0]-v[1][2],n[1][0]-n[1][2]+5)
            np.testing.assert_allclose(l[0],n[0],atol=2)
            self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(),sha)
            print("Decoded color RGB: Natural neutral",n[0],"Warm neutral",w[0],"Vibrant red",v[1],flush=True)

class ColorAPI(unittest.TestCase):
    def setUp(self):
        self.pid="color-"+uuid.uuid4().hex
        self.f=folder(self.pid);self.f.mkdir()
        (self.f/"prepared.mp4").write_bytes(b"prepared fixture")
        put({"id":self.pid,"created_at":now(),"settings":copy.deepcopy(CONFIG),"original_name":"test.mp4","original_file":"original.mp4",
             "status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":6.0,
             "cues":copy.deepcopy(CUES),"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[],
             "opening_hook_choice":{"revision":3,"cue_index":1}})
        save_review_files(get(self.pid),original=True)
        self.client=TestClient(app,base_url="http://localhost:8765")
        self.url="/api/projects/"+self.pid

    def choose(self,style,rev=3):
        return self.client.put(self.url+"/render-color",json={"revision":rev,"color_treatment":style})

    def test_selection_keeps_approval_prepared_hook_and_review(self):
        before=(self.f/"reviewed.srt").read_bytes()
        self.assertEqual(self.choose("warm",2).status_code,409)
        self.assertEqual(self.choose("invalid").status_code,422)
        r=self.choose("warm");self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["smart_color"]["effective"],"warm")
        current=self.client.get(self.url).json()
        self.assertEqual(current["settings"]["color_treatment"],"warm")
        self.assertEqual(current["approved_revision"],3)
        self.assertEqual(current["opening_hook"]["selected"]["cue_index"],1)
        self.assertEqual((self.f/"reviewed.srt").read_bytes(),before)
        self.assertEqual((self.f/"prepared.mp4").read_bytes(),b"prepared fixture")
        p=get(self.pid);p["status"]="rendering";put(p)
        self.assertEqual(self.choose("natural").status_code,409)

    def test_legacy_no_double_grade_and_render_config_compat(self):
        p=get(self.pid);p["settings"]["warm_grade"]=True;put(p)
        self.assertEqual(self.choose("warm").status_code,409)
        self.assertEqual(self.choose("vibrant").status_code,409)
        self.assertTrue(self.client.get(self.url).json()["smart_color"]["locked"])
        self.assertEqual(self.choose("natural").status_code,200)
        self.assertEqual(self.client.put(self.url+"/render-config",json={**CONFIG,"noise_reduction":True}).status_code,200)
        self.assertTrue(get(self.pid)["settings"]["noise_reduction"])
        self.assertEqual(self.client.put(self.url+"/render-config",json=CONFIG).status_code,200)
        self.assertTrue(get(self.pid)["settings"]["noise_reduction"])
        self.assertEqual(get(self.pid)["approved_revision"],3)

    def test_real_render_color_audio_cold_copy_together(self):
        ff("-f","lavfi","-i","color=c=0x808080:s=1080x1920:r=30:d=6",
           "-f","lavfi","-i","sine=frequency=660:sample_rate=48000:duration=6",
           "-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",self.f/"prepared.mp4")
        from backend.main import MUSIC
        track="color-music-"+uuid.uuid4().hex+".wav"
        ff("-f","lavfi","-i","sine=frequency=150:sample_rate=48000:duration=0.8",MUSIC/track)
        p=get(self.pid);p["settings"].update(music=track,music_volume=25,noise_reduction=True,color_treatment="warm");put(p)
        digest=hashlib.sha256((self.f/"prepared.mp4").read_bytes()).hexdigest()
        with patch("backend.main.generate",return_value={}):
            render_job(self.pid)
        p=get(self.pid);self.assertEqual(p["status"],"rendered",p.get("error"))
        o=p["outputs"][-1];out=OUTPUT/o["folder"]
        self.assertAlmostEqual(duration(out/o["video_filename"]),7.5,delta=.08)
        self.assertEqual(o["opening_hook"]["action"],"cold_copy")
        self.assertEqual(o["smart_color"]["effective"],"warm")
        metadata=json.loads((out/"creative_direction.json").read_text())
        self.assertTrue(metadata["smart_audio"]["ducking"])
        self.assertTrue(metadata["smart_audio"]["noise_reduction"])
        self.assertEqual(metadata["smart_color"]["effective"],"warm")
        tracks=probe(out/o["video_filename"])["streams"]
        v=next(x for x in tracks if x["codec_type"]=="video")
        a=next(x for x in tracks if x["codec_type"]=="audio")
        self.assertLess(abs(float(v["duration"])-float(a["duration"])),.07)
        self.assertEqual(hashlib.sha256((self.f/"prepared.mp4").read_bytes()).hexdigest(),digest)
        self.assertEqual(p["approved_revision"],3)
        (MUSIC/track).unlink()

    def test_new_project_neutral_master_and_old_explicit_flag(self):
        with patch("backend.main.EXEC.submit"):
            for override,expected in (({},False),({"warm_grade":True},True)):
                r=self.client.post("/api/projects",data={"config":json.dumps({"product":"Parfum","problem":"Aroma",**override})},
                   files={"video":("source.mp4",b"fixture","video/mp4")})
                self.assertEqual(r.status_code,201,r.text)
                self.assertEqual(r.json()["settings"]["warm_grade"],expected)
                self.assertEqual(r.json()["settings"]["color_treatment"],"natural")

if __name__=="__main__":unittest.main()
