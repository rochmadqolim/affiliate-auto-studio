"""Regression tests for v0.1.1 caption timing and visible motion graphics."""
from __future__ import annotations
import copy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from engine.creative import ACTIVE_COLOR, LABELS, analyze, build_ass, contextual_overlay, render, word_intervals
from engine.video import probe

CUES=[
    {"start":0.0,"end":2.4,"text":"Parfum ini tahan lama",
     "words":[{"start":.1,"end":.5,"text":"Parfum"},
              {"start":.6,"end":.9,"text":"ini"},
              {"start":1.0,"end":1.35,"text":"tahan"},
              {"start":1.5,"end":2.2,"text":"lama"}]},
    {"start":2.6,"end":3.8,"text":"Cek detail produk","words":[]},
]
CONFIG={"style":"Cinematic Editorial","caption_mode":"word","motion":True,"auto_zoom":True,"music_volume":10}

def direction(framework="PAS"):
    return analyze(copy.deepcopy(CUES),"Parfum","Parfum cepat hilang",framework,CONFIG["style"],4.0)

def caption_lines(ass):
    return [line for line in ass.splitlines() if line.startswith("Dialogue:") and ",Caption," in line]

def accent_lines(ass):
    return [line for line in ass.splitlines() if line.startswith("Dialogue:") and ",Accent," in line]

class MotionTests(unittest.TestCase):
    def test_stage_labels_not_burned_in(self):
        for framework in ("AIDA","PAS","BAB"):
            d=direction(framework)
            self.assertTrue(d["events"])
            self.assertEqual(d["events"][0]["label"],"Attention")
            ass=build_ass(d,CONFIG)
            overlay=accent_lines(ass)
            self.assertFalse(any("tahan lama" in line for line in overlay)) # v0.7.0 clean opening
            self.assertTrue(any("Cek detail produk" in line for line in overlay))
            for line in overlay:
                self.assertFalse(any(line.endswith(label) for label in LABELS.values()),line)
    def test_negation_preserved(self):
        self.assertEqual(contextual_overlay("Parfum tidak tahan lama",["parfum"],"problem","Parfum"),"tidak tahan lama")
        self.assertIn("tidak",contextual_overlay("Wanginya tidak terlalu tahan lama",["wanginya"],"problem","Parfum"))
        self.assertEqual(contextual_overlay("Produk ini",[],"solution","Parfum"),"")
    def test_active_word_has_own_color_and_true_pauses(self):
        intervals=word_intervals(CUES[0])
        self.assertEqual(intervals[:5],[(0.0,.1,-1),(.1,.5,0),(.5,.6,-1),(.6,.9,1),(.9,1.0,-1)])
        ass=build_ass(direction(),CONFIG)
        lines=caption_lines(ass)
        self.assertTrue(any("0:00:00.10,0:00:00.50" in x and ACTIVE_COLOR in x and "}Parfum{" in x for x in lines))
        self.assertTrue(any("0:00:00.50,0:00:00.60" in x and ACTIVE_COLOR not in x for x in lines))
        self.assertTrue(any("0:00:01.50,0:00:02.20" in x and ACTIVE_COLOR in x and "}lama{" in x for x in lines))
        self.assertTrue(all(x.count(ACTIVE_COLOR)<=1 for x in lines))
        self.assertNotIn(ACTIVE_COLOR,build_ass(direction(),{**CONFIG,"caption_mode":"phrase"}))
        self.assertFalse(accent_lines(build_ass(direction(),{**CONFIG,"motion":False})))
    def test_edited_cue_uses_estimated_alignment(self):
        cue={"start":0.0,"end":3.0,"text":"Satu dua tiga","words":[]}
        self.assertEqual(word_intervals(cue),[(0.0,1.059,0),(1.059,1.941,1),(1.941,3.0,2)])
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_actual_render_pixels(self):
        # Synthetic background and tone, deterministic supplied word timestamps.
        # Inspect H.264 frames to prove yellow moves between words and disappears in a pause.
        with tempfile.TemporaryDirectory(prefix="aas-motion-") as tmp:
            root=Path(tmp)
            source=root/"source.mp4"
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y",
                            "-f","lavfi","-i","color=c=0x24333b:s=1080x1920:r=30:d=4",
                            "-f","lavfi","-i","sine=frequency=220:duration=4",
                            "-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",str(source)],check=True)
            final=render(source,root/"render",direction(),CONFIG,4.0,None,lambda _p,_m:None)
            video=next(s for s in probe(final)["streams"] if s["codec_type"]=="video")
            self.assertEqual((video["width"],video["height"],video["codec_name"],video["r_frame_rate"]),(1080,1920,"h264","30/1"))
            # Bottom caption region. Detect yellow pixels using a relaxed RGB threshold
            # because H.264/chroma subsampling changes the exact requested RGB.
            def yellow_at(t):
                raw=subprocess.check_output(["ffmpeg","-hide_banner","-loglevel","error","-ss",str(t),"-i",str(final),
                                            "-vf","crop=1080:400:0:1450","-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
                count=sum(1 for r,g,b in zip(raw[0::3],raw[1::3],raw[2::3]) if r>175 and g>165 and b<125 and r-b>70)
                return count
            self.assertGreater(yellow_at(.3),80)
            self.assertLess(yellow_at(.55),15)
            self.assertGreater(yellow_at(1.75),80)
            print("Rendered H.264: word 1 yellow, pause no yellow, word 4 yellow.")
            # For optional local visual inspection only.
            if __import__("os").environ.get("AAS_TEST_MOTION_ARTIFACT_DIR"):
                target=Path(__import__("os").environ["AAS_TEST_MOTION_ARTIFACT_DIR"])
                target.mkdir(parents=True,exist_ok=True)
                shutil.copy2(final,target/"motion-test.mp4")
                shutil.copy2(root/"render"/"motion.ass",target/"motion-test.ass")

if __name__=="__main__":
    unittest.main()
