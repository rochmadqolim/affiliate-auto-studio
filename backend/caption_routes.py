"""Publishing API. Keep captions separate from render/subtitle revisions."""
from fastapi import HTTPException
from pydantic import BaseModel, Field
from typing import Literal
from engine.smart_caption import MAX_CHARS, ensure, regenerate, view

class CaptionEdit(BaseModel):
    text: str = Field(max_length=MAX_CHARS)
    revision: int = Field(ge=1,strict=True)

class CaptionGenerate(BaseModel):
    slot: Literal[0,1]|None = None
    revisions: tuple[int,int]

def register(app,get,put,lock):
    def ready(pid):
        p=get(pid)
        if p["settings"].get("content_mode")=="sharing":
            raise HTTPException(409,"Smart Affiliate Caption hanya tersedia di Affiliate Mode.")
        if not p.get("outputs"):
            raise HTTPException(409,"Render final terlebih dahulu.")
        return p

    @app.post("/api/projects/{pid}/publishing/ensure")
    def initialize_caption(pid: str):
        with lock:
            p=ready(pid)
            if ensure(p):put(p)
            return view(p)

    @app.put("/api/projects/{pid}/publishing/{slot}")
    def edit_caption(pid: str,slot: Literal["0","1"],body: CaptionEdit):
        with lock:
            p=ready(pid)
            if not p.get("publishing"):
                raise HTTPException(409,"Smart Caption belum dimuat.")
            item=p["publishing"]["suggestions"][int(slot)]
            if item["revision"]!=body.revision:
                raise HTTPException(409,"Caption diubah di perangkat lain. Salin draft jika perlu, lalu muat ulang.")
            if item["text"]!=body.text:
                item.update(text=body.text,revision=item["revision"]+1)
                put(p)
            return view(p)

    @app.post("/api/projects/{pid}/publishing/regenerate")
    def generate_caption(pid: str,body: CaptionGenerate):
        with lock:
            p=ready(pid)
            if not p.get("publishing"):
                raise HTTPException(409,"Smart Caption belum dimuat.")
            items=p["publishing"]["suggestions"]
            indices=range(2) if body.slot is None else [body.slot]
            if any(items[i]["revision"]!=body.revisions[i] for i in indices):
                raise HTTPException(409,"Caption diubah di perangkat lain. Muat ulang dahulu.")
            regenerate(p,body.slot)
            put(p)
            return view(p)
