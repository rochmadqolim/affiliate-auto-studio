"""Smart Thumbnail project endpoints; registered with existing app locks."""
import io,json,os,re,uuid,hashlib,shutil
from pathlib import Path
from fastapi import HTTPException, UploadFile, File
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from typing import Literal
from PIL import Image,ImageFont,ImageOps
from engine import smart_thumbnail as st, thumbnail_studio as ts
from engine.video_cover import VideoCover, config as cover_config, render_layer, append_graph
from engine.visual_fonts import fonts_dir,custom_fonts,font,font_path,FILES,shared_font_path
from backend.daily_logging import LOG,measured
from engine.output_naming import output_stem, attachment

class ThumbnailOptions(BaseModel):
    """A simple view model; full Design remains for stored legacy documents."""
    hook:str=Field("",max_length=400)
    source:Literal["auto","manual","upload"]="auto"
    time:float|None=Field(None,ge=0,le=86400)
    upload:str=Field("",pattern=r"^(?:[a-f0-9]{32})?$")
    font:str=Field("",max_length=100)
    next_frame:bool=False


class FontInstall(BaseModel):
    family:str=Field(min_length=1,max_length=100)
class StudioBody(BaseModel):
    revision:int=Field(ge=0)
    design:ts.StudioDesign|None=None
    legacy:st.Design|None=None
    video_cover:VideoCover|None=None
class StudioSource(ThumbnailOptions):
    preset:ts.Preset="Triple Impact"

def register(app,get,put,folder,ensure_idle,ranked_for,hook_for,LOCK,VISUAL_LOCK,DATA,MODELS):
    model=MODELS/"smart-thumbnail"/"u2net.onnx";tess=MODELS/"smart-thumbnail"/"tessdata"
    store=DATA/"smart_templates.json"
    def project(pid):
        p=get(pid);ensure_idle(p)
        root=folder(pid)/"smart_thumbnail";root.mkdir(exist_ok=True)
        return p,root,folder(pid)/"prepared.mp4"
    def validate(p,d):
        if d.source!="upload" and d.time>=max(.01,float(p.get("duration") or 0)):raise ValueError("Waktu frame di luar durasi")
    def call(fn):
        try:return fn()
        except HTTPException:raise
        except Exception as e:
            LOG.exception("smart thumbnail operation failed")
            raise HTTPException(422,str(e)[:500]) from e
    def load_templates():
        return json.loads(store.read_text(encoding="utf-8")) if store.exists() else []
    def image_upload(file):
        raw=file.file.read(15*1024*1024+1)
        if len(raw)>15*1024*1024:raise ValueError("Gambar maksimal 15 MB")
        im=Image.open(io.BytesIO(raw))
        if im.width*im.height>25_000_000:raise ValueError("Gambar terlalu besar")
        return ImageOps.exif_transpose(im).convert("RGB")
    @app.get("/api/fonts")
    def list_fonts():return custom_fonts()
    @app.get("/api/fonts/{name}")
    def get_font(name:str):
        f=next((f for f in custom_fonts() if f["file"]==name),None)
        if not f:raise HTTPException(404,"Font tidak ditemukan")
        return FileResponse(shared_font_path(name),media_type="font/otf" if name.endswith(".otf") else "font/ttf")
    @app.post("/api/fonts")
    def upload_font(file:UploadFile=File(...)):
        def action():
            ext=Path(file.filename or "").suffix.lower()
            if ext not in (".ttf",".otf"):raise ValueError("Gunakan TTF atau OTF")
            raw=file.file.read(20*1024*1024+1)
            if len(raw)>20*1024*1024:raise ValueError("Font maksimal 20 MB")
            name=ImageFont.truetype(io.BytesIO(raw),24).getname()[0]
            if not name or len(name)>100 or any(c in name for c in ",{}\\") or any(ord(c)<32 for c in name):raise ValueError("Nama font tidak didukung")
            if name in FILES or name in {f["family"] for f in custom_fonts()}:raise ValueError("Font family sudah tersedia")
            root=fonts_dir();root.mkdir(exist_ok=True,parents=True)
            (root/(hashlib.sha256(raw).hexdigest()[:32]+ext)).write_bytes(raw)
            font_path.cache_clear();font.cache_clear()
            LOG.info("custom font imported family=%s",name);return custom_fonts()
        with VISUAL_LOCK:return call(action)
    @app.get("/api/thumbnail-studio/fonts")
    def thumbnail_fonts():return ts.font_catalog()
    @app.post("/api/thumbnail-studio/fonts")
    def thumbnail_font_install(body:FontInstall):
        with VISUAL_LOCK:return call(lambda:ts.download_font(body.family))
    @app.get("/api/projects/{pid}/smart")
    def state(pid:str):
        p=get(pid);hook=hook_for(p);designs=st.presets(st.hook_options(hook)[0] if hook else "")
        return {"hook":hook,"hooks":st.hook_options(hook),"presets":designs,"templates":load_templates(),"design":p["settings"].get("smart_thumbnail"),"duration":p.get("duration") or 0,"model_ready":model.is_file(),"ocr_ready":shutil.which(os.environ.get("AAS_TESSERACT","tesseract")) is not None and all((tess/(x+".traineddata")).is_file() for x in ("eng","ind"))}
    @app.get("/api/projects/{pid}/smart/frames")
    def frames(pid:str):
        def action():
            p,root,video=project(pid);r=ranked_for(p,hook_for(p))[:5]
            return [{"time":x["time"],"image":st.data_uri(st.extract_frame(video,x["time"],270,480),True)} for x in r]
        with VISUAL_LOCK,measured("smart_frames",pid):return call(action)
    @app.post("/api/projects/{pid}/smart/upload")
    def upload(pid:str,file:UploadFile=File(...)):
        def action():
            p,root,video=project(pid);ident=uuid.uuid4().hex
            ImageOps.fit(image_upload(file),(st.W,st.H)).save(root/(ident+".png"));return {"upload":ident}
        with VISUAL_LOCK:return call(action)
    @app.post("/api/projects/{pid}/smart/mask")
    def mask(pid:str,file:UploadFile=File(...)):
        def action():
            p,root,video=project(pid);ident=uuid.uuid4().hex
            image_upload(file).convert("L").resize((st.W,st.H)).save(root/(ident+".manual.png"));return {"mask":ident}
        with VISUAL_LOCK:return call(action)
    @app.post("/api/projects/{pid}/smart/segment")
    def segmentation(pid:str,d:st.Design):
        def action():
            p,root,video=project(pid);validate(p,d);img=st.source_image(root,video,d)
            m=st.segment(img,root,model);buf=io.BytesIO();m.save(buf,"PNG")
            import base64
            return {"mask":"data:image/png;base64,"+base64.b64encode(buf.getvalue()).decode()}
        with VISUAL_LOCK,measured("smart_segment",pid):return call(action)
    @app.post("/api/projects/{pid}/smart/reference")
    def reference(pid:str,file:UploadFile=File(...)):
        def action():
            project(pid);return st.reference(image_upload(file),tess,model,logger=LOG).model_dump()
        with VISUAL_LOCK,measured("smart_reference",pid):return call(action)
    @app.post("/api/projects/{pid}/smart/preview")
    def preview(pid:str,d:st.Design):
        def action():
            p,root,video=project(pid);validate(p,d)
            return {"image":st.data_uri(st.render_project(root,video,d,model))}
        with VISUAL_LOCK,measured("smart_preview",pid):return call(action)
    @app.post("/api/projects/{pid}/smart/download")
    def download(pid:str,d:st.Design):
        def action():
            p,root,video=project(pid);validate(p,d)
            image=st.render_project(root,video,d,model)
            name=output_stem(p["settings"])+"_thumbnail.jpg"
            return Response(st.jpeg(image),media_type="image/jpeg",headers={
                "Content-Disposition":attachment(name),
                "Cache-Control":"no-store"})
        with VISUAL_LOCK,measured("smart_download",pid):return call(action)
    @app.post("/api/projects/{pid}/smart/options")
    def options(pid:str,body:ThumbnailOptions):
        def action():
            p,root,video=project(pid)
            hook=" ".join(body.hook.split())
            if not hook:raise ValueError("Isi hook thumbnail terlebih dahulu.")
            if body.font and body.font not in {f["family"] for f in custom_fonts()}:
                raise ValueError("Font kustom tidak tersedia.")
            source=body.source;ts=body.time
            if body.next_frame or (source=="auto" and ts is None):
                ranked=ranked_for(p,hook)
                if not ranked:raise ValueError("Frame video belum tersedia.")
                match=next((i for i,row in enumerate(ranked) if ts is not None and abs(row["time"]-ts)<.051),-1)
                ts=ranked[(match+1)%len(ranked) if body.next_frame else 0]["time"]
                source="auto"
            d=st.Design(source=source,time=ts or 0,upload=body.upload if source=="upload" else "")
            validate(p,d)
            image=st.source_image(root,video,d)
            rows=[]
            for design in st.presets(hook):
                candidate=st.Design.model_validate({**design,"source":d.source,"time":d.time,"upload":d.upload})
                if body.font:
                    for layer in candidate.layers:
                        if layer.kind=="text":layer.font=body.font
                try:
                    preview=st.data_uri(st.render(image,candidate,root,model),True)
                    rows.append({"design":candidate.model_dump(),"image":preview})
                except Exception as exc:
                    LOG.warning("smart_options project=%s template=%s failed=%s",pid,candidate.name,exc)
                    rows.append({"design":candidate.model_dump(),"image":"","error":str(exc)[:160]})
            # Local rule-based suggestion, no LLM or extra inference: longer
            # copy gets the larger editorial layout; short hooks get impact.
            order=["Bold Impact","Keyword Banner","Social Card","Editorial Serif Center","Editorial Serif Left"] if len(hook.split())<=5 else ["Editorial Serif Left","Editorial Serif Center","Social Card","Keyword Banner","Bold Impact"]
            recommended=next((name for name in order if any(r["design"]["name"]==name and r["image"] for r in rows)),"")
            return {"options":rows,"recommended":recommended,"source":d.source,"time":d.time,"upload":d.upload}
        with VISUAL_LOCK,measured("smart_options",pid):return call(action)
    @app.post("/api/projects/{pid}/smart/gallery")
    def gallery(pid:str,d:st.Design):
        def action():
            p,root,video=project(pid);validate(p,d)
            source=st.source_image(root,video,d)
            rows=[]
            for design in st.presets(" ".join(l.text for l in d.layers if l.kind=="text") or hook_for(p)):
                candidate=st.Design.model_validate({**design,"source":d.source,"time":d.time,"upload":d.upload,"mask":d.mask})
                try: image=st.data_uri(st.render(source,candidate,root,model),True)
                except Exception as e:
                    rows.append({"design":candidate.model_dump(),"image":"","error":str(e)[:160]});continue
                rows.append({"design":candidate.model_dump(),"image":image})
            return rows
        with VISUAL_LOCK,measured("smart_gallery",pid):return call(action)
    @app.post("/api/projects/{pid}/smart/recommend")
    def recommend(pid:str,d:st.Design):
        def action():
            p,root,video=project(pid);validate(p,d);opts=st.hook_options(hook_for(p));hook=" ".join(l.text for l in d.layers if l.kind=="text" and l.text) or (opts[0] if opts else "")
            designs=st.presets(hook)
            ranked=ranked_for(p,hook)[:3] if d.source=="auto" else []
            rows=[]
            for i,n in enumerate([0,2,3]):
                candidate=st.Design.model_validate({**designs[n],"source":d.source,"upload":d.upload,"time":ranked[i%len(ranked)]["time"] if ranked else d.time})
                rows.append({"design":candidate.model_dump(),"image":st.data_uri(st.render_project(root,video,candidate,model),True)})
            return rows
        with VISUAL_LOCK,measured("smart_recommend",pid):return call(action)
    @app.put("/api/projects/{pid}/smart")
    def apply(pid:str,d:st.Design):
        def action():
            p,root,video=project(pid);validate(p,d)
            image=st.render_project(root,video,d,model)
            p["settings"]["smart_thumbnail"]=d.model_dump();p["settings"].pop("thumbnail_studio",None);p["thumbnail_revision"]=p.get("thumbnail_revision",0)+1;put(p)
            return {"image":st.data_uri(image)}
        with VISUAL_LOCK,LOCK,measured("smart_apply",pid):return call(action)
    @app.delete("/api/projects/{pid}/smart")
    def reset(pid:str):
        with VISUAL_LOCK,LOCK:
            p,_,_=project(pid);p["settings"].pop("smart_thumbnail",None);p["settings"].pop("thumbnail_studio",None);p["thumbnail_revision"]=p.get("thumbnail_revision",0)+1;put(p);return {"ok":True}
    @app.post("/api/smart/templates")
    def save_template(d:st.Design):
        with VISUAL_LOCK:
            templates=load_templates()
            if len(templates)>=100:raise HTTPException(409,"Maksimal 100 template")
            # Never retain project-specific images or masks in global templates.
            template=d.model_copy(update={"source":"auto","time":0,"upload":"","mask":""}).model_dump()
            templates.append(template);tmp=store.with_suffix(".tmp");tmp.write_text(json.dumps(templates,ensure_ascii=False),encoding="utf-8");os.replace(tmp,store);return templates

    def choose_source(p,root,video,body):
        hook=body.hook.strip() or hook_for(p)
        source,when,upload=body.source,body.time,body.upload
        if body.next_frame or (source=="auto" and when is None):
            ranked=ranked_for(p,hook)
            if not ranked:raise ValueError("Frame video belum tersedia")
            ix=next((i for i,r in enumerate(ranked) if when is not None and abs(r["time"]-when)<.051),-1)
            source="auto";when=ranked[(ix+1)%len(ranked) if body.next_frame else 0]["time"];upload=""
        src=st.Design(source=source,time=when or 0,upload=upload if source=="upload" else "")
        validate(p,src)
        im=st.source_image(root,video,src)
        return dict(source=src.source,time=src.time,upload=src.upload,y=ts.face_position(im))
    @app.get("/api/projects/{pid}/smart/studio")
    def studio_state(pid:str):
        p=get(pid);s=p["settings"];hook=hook_for(p)
        return {"design":s.get("thumbnail_studio"),"legacy":s.get("smart_thumbnail"),"revision":p.get("thumbnail_revision",0),
                "hook":hook,"hooks":st.hook_options(hook),"presets":ts.NAMES,"templates":load_templates(),"duration":p.get("duration") or 0,
                "model_ready":model.is_file(),"fonts":ts.font_catalog(),"video_cover":cover_config(s).model_dump()}
    @app.post("/api/projects/{pid}/smart/studio/source")
    def studio_source(pid:str,body:StudioSource):
        with VISUAL_LOCK:
            return call(lambda:choose_source(*project(pid),body))
    @app.post("/api/projects/{pid}/smart/studio/options")
    def studio_options(pid:str,body:StudioSource):
        def action():
            p,root,video=project(pid)
            src=choose_source(p,root,video,body)
            hook=body.hook.strip() or hook_for(p)
            if not hook:raise ValueError("Isi hook thumbnail terlebih dahulu")
            rows=[]
            for name in ts.NAMES:
                d=ts.make(name,hook,**src)
                im=ts.render(root,video,d,model,preview_width=270)
                rows.append({"design":d.model_dump(),"image":st.data_uri(im,True)})
            return {"options":rows,"recommended":"Triple Impact" if len(hook.split())<=7 else "Editorial Classic",**src}
        with VISUAL_LOCK,measured("thumbnail_studio_gallery",pid):return call(action)
    @app.post("/api/projects/{pid}/smart/studio/preset")
    def studio_preset(pid:str,body:StudioSource):
        def action():
            p,root,video=project(pid)
            src=choose_source(p,root,video,body);d=ts.make(body.preset,body.hook,**src)
            return d.model_dump()
        with VISUAL_LOCK:return call(action)
    @app.post("/api/projects/{pid}/smart/studio/asset")
    def studio_asset(pid:str,file:UploadFile=File(...)):
        def action():
            _,root,_=project(pid)
            raw=file.file.read(15*1024*1024+1)
            if len(raw)>15*1024*1024:raise ValueError("Gambar maksimal 15 MB")
            im=Image.open(io.BytesIO(raw))
            if im.width*im.height>25_000_000:raise ValueError("Gambar terlalu besar")
            im=ImageOps.exif_transpose(im).convert("RGBA");im.thumbnail((1920,1920),Image.Resampling.LANCZOS)
            ident=uuid.uuid4().hex;im.save(root/(ident+".asset.png"))
            return {"asset":ident}
        with VISUAL_LOCK:return call(action)
    def exact_design(body):
        if (body.design is None)==(body.legacy is None):raise ValueError("Pilih satu desain thumbnail")
        return body.design or body.legacy
    def render_studio(root,video,d):
        return ts.render(root,video,d,model) if isinstance(d,ts.StudioDesign) else st.render_project(root,video,d,model)
    def compact_preview(root,video,d):
        if isinstance(d,ts.StudioDesign):return ts.preview(root,video,d,model)
        im=render_studio(root,video,d)
        import base64
        buf=io.BytesIO();im.resize((540,960),Image.Resampling.LANCZOS).save(buf,"JPEG",quality=87)
        return "data:image/jpeg;base64,"+base64.b64encode(buf.getvalue()).decode()
    @app.post("/api/projects/{pid}/smart/studio/preview")
    def studio_preview(pid:str,body:StudioBody):
        def action():
            p,root,video=project(pid);d=exact_design(body);validate(p,d)
            return {"image":compact_preview(root,video,d)}
        with VISUAL_LOCK,measured("thumbnail_studio_preview",pid):return call(action)
    @app.put("/api/projects/{pid}/smart/studio")
    def studio_save(pid:str,body:StudioBody):
        def action():
            p,root,video=project(pid);d=exact_design(body);validate(p,d)
            if p.get("thumbnail_revision",0)!=body.revision:raise HTTPException(409,"Thumbnail berubah di perangkat lain. Reload saved design.")
            image=compact_preview(root,video,d)
            if isinstance(d,ts.StudioDesign):p["settings"]["thumbnail_studio"]=d.model_dump()
            else:
                p["settings"]["smart_thumbnail"]=d.model_dump();p["settings"].pop("thumbnail_studio",None)
            if body.video_cover is not None:p["settings"]["video_cover"]=body.video_cover.model_dump()
            p["thumbnail_revision"]=body.revision+1;put(p)
            return {"image":image,"revision":p["thumbnail_revision"]}
        with VISUAL_LOCK,LOCK,measured("thumbnail_studio_save",pid):return call(action)
    @app.get("/api/projects/{pid}/smart/studio/video-layer")
    def studio_video_layer(pid:str,revision:int):
        """One compact still per saved design; never encode a preview video."""
        def action():
            p,root,video=project(pid);s=p["settings"]
            if p.get("thumbnail_revision",0)!=revision:raise HTTPException(409,"Reload saved design.")
            c=cover_config(s)
            if not c.enabled:raise ValueError("Aktifkan Video Cover terlebih dahulu.")
            d=ts.StudioDesign.model_validate(s["thumbnail_studio"]) if s.get("thumbnail_studio") else st.Design.model_validate(s["smart_thumbnail"])
            if c.type=="overlay":
                if isinstance(d,ts.StudioDesign):im=ts.render(root,video,d,model,preview_width=540,overlay_only=True)
                else:im=st.render(st.source_image(root,video,d),d,root,model,overlay_only=True).resize((540,960),Image.Resampling.LANCZOS)
                buf=io.BytesIO();im.save(buf,"PNG")
                return Response(buf.getvalue(),media_type="image/png",headers={"Cache-Control":"no-store"})
            import base64
            return Response(base64.b64decode(compact_preview(root,video,d).split(",",1)[1]),media_type="image/jpeg",headers={"Cache-Control":"no-store"})
        with VISUAL_LOCK,LOCK,measured("video_cover_layer",pid):return call(action)
    @app.get("/api/projects/{pid}/smart/studio/video-preview")
    def studio_video_preview(pid:str,revision:int):
        def action():
            import tempfile
            from engine.video import run_ffmpeg, encode_video
            p,root,video=project(pid);s=p["settings"]
            if p.get("thumbnail_revision",0)!=revision:raise HTTPException(409,"Reload saved design.")
            c=cover_config(s)
            if not c.enabled:raise ValueError("Aktifkan Video Cover terlebih dahulu.")
            d=ts.StudioDesign.model_validate(s["thumbnail_studio"]) if s.get("thumbnail_studio") else st.Design.model_validate(s["smart_thumbnail"])
            with tempfile.TemporaryDirectory(prefix="aas-cover-preview-") as tmp:
                out=Path(tmp);image=out/"cover.png"
                if c.type=="overlay":render_layer(root,video,s,model,image)
                else:render_studio(root,video,d).save(image)
                total=min(float(p["duration"]),float(c.duration)+1.)
                args=["-t",str(total),"-i",str(video.resolve())]
                from engine.framing import filters as framing_filters
                graph=["[0:v]"+",".join(["fps=30",*framing_filters(s),"scale=540:960","setsar=1","setpts=PTS-STARTPTS"])+"[v0]","[0:a]aresample=48000,asetpts=PTS-STARTPTS[a0]"]
                v,a,total=append_graph(args,graph,"[v0]","[a0]",s,total,image,1,540,960)
                run_ffmpeg(args+["-filter_complex",";".join(graph),"-map",v,"-map",a,"-t",str(total),*encode_video("ultrafast"),"preview.mp4"],out,total,label="Video Cover preview")
                return Response((out/"preview.mp4").read_bytes(),media_type="video/mp4",headers={"Cache-Control":"no-store"})
        with VISUAL_LOCK, LOCK:return call(action)
    @app.post("/api/projects/{pid}/smart/studio/download")
    def studio_download(pid:str,body:StudioBody):
        def action():
            p,root,video=project(pid);d=exact_design(body);validate(p,d)
            if p.get("thumbnail_revision",0)!=body.revision:raise HTTPException(409,"Thumbnail berubah di perangkat lain. Reload saved design.")
            key="thumbnail_studio" if isinstance(d,ts.StudioDesign) else "smart_thumbnail"
            if p["settings"].get(key)!=d.model_dump() or (key=="smart_thumbnail" and p["settings"].get("thumbnail_studio")):raise HTTPException(409,"Simpan perubahan sebelum download")
            name=output_stem(p["settings"])+"_thumbnail.jpg"
            return Response(st.jpeg(render_studio(root,video,d)),media_type="image/jpeg",headers={"Content-Disposition":attachment(name),"Cache-Control":"no-store"})
        with VISUAL_LOCK,measured("thumbnail_studio_download",pid):return call(action)
