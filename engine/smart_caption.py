"""Offline, project-level Indonesian publishing copy. No invented product claims."""
from __future__ import annotations

import re
import unicodedata

MAX_CHARS = 150
HISTORY_LIMIT = 48

# Match product identity first; use problem/narration only for contextual topics.
# Tags describe the subject, not a promise of efficacy.
CATEGORIES = (
    (r"shampoo|sampo|keramas", "Shampoo", "PerawatanRambut"),
    (r"sunscreen|sunblock|tabir surya|spf", "Sunscreen", "Skincare"),
    (r"serum|moisturizer|skincare|pelembap|moisturiser|facial wash|toner", "Skincare", "PerawatanKulit"),
    (r"parfum|perfume|body mist|eau de", "Parfum", "Wewangian"),
    (r"pomade|hair ?wax|hairspray|hair spray|hair styling", "HairStyling", "PerawatanRambut"),
    (r"sabun|body wash|body lotion", "BodyCare", "PerawatanTubuh"),
    (r"lipstik|lipstick|lip tint|liptint|makeup|cushion", "Makeup", "Beauty"),
    (r"sepatu|sneakers|sandal", "AlasKaki", "Fashion"),
    (r"tas|backpack|ransel", "Tas", "Fashion"),
    (r"baju|kaos|kemeja|jaket|celana|hijab", "Fashion", "OutfitHarian"),
    (r"charger|powerbank|power bank|kabel|earphone|headset|keyboard|mouse", "AksesoriGadget", "Gadget"),
    (r"blender|rice cooker|air fryer|wajan|panci|alat masak", "AlatDapur", "PeralatanRumah"),
    (r"botol minum|tumbler", "BotolMinum", "PerlengkapanHarian"),
    (r"vacuum|pel lantai|sapu|pembersih", "PeralatanRumah", "PerawatanRumah"),
)
TOPICS = (
    (r"lepek|rambut berminyak", "RambutLepek", "rambut lepek", "PerawatanRambut"),
    (r"ketombe", "Ketombe", "ketombe", "PerawatanRambut"),
    (r"wax|hairspray|hair spray|residu|berlapis", "ResiduStyling", "residu styling", "PerawatanRambut"),
    (r"rontok", "RambutRontok", "rambut rontok", "PerawatanRambut"),
    (r"rambut kering|kusut", "RambutKering", "rambut kering", "PerawatanRambut"),
    (r"jerawat|beruntusan", "KulitBerjerawat", "kulit berjerawat", "Skincare"),
    (r"kulit kering|kulit dehidrasi", "KulitKering", "kulit kering", "Skincare"),
    (r"kulit kusam|wajah kusam", "KulitKusam", "kulit kusam", "Skincare"),
    (r"sinar matahari|uv|spf", "ProteksiMatahari", "paparan matahari", "Skincare"),
    (r"bau badan|bau keringat", "BauBadan", "bau badan", "PerawatanTubuh"),
    (r"baterai|daya habis|charging", "PengisianDaya", "pengisian daya", "Gadget"),
    (r"ruang sempit|hemat tempat|penyimpanan", "HematTempat", "ruang terbatas", "PeralatanRumah"),
)
STOPWORDS = set("yang dan dengan untuk dari pada ini itu aku kamu kalian tidak bukan sudah belum masih banget bangetnya karena kalau juga bisa lebih ada jadi produk masalah saat pakai merk merek the of a an is are review video solusi ingin mau agar tanpa sangat semua dalam tentang bikin seperti".split())

def clean(value):
    """Normalize input; don't allow source hashtags or markup inside generated text."""
    return re.sub(r"\s+", " ", re.sub(r"[#<>\x00-\x1f]", " ", str(value or ""))).strip(" .!?;,:-")

def compact(value, limit):
    value = clean(value)
    if len(value) <= limit:
        return value
    return value[:limit+1].rsplit(" ", 1)[0] if " " in value[:limit+1] else value[:limit]

def tag(value):
    parts = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", str(value)), flags=re.UNICODE)
    result = "".join(p[0].upper()+p[1:] for p in parts)
    # Avoid splitting a long product into a meaningless fragment.
    if len(result) > 18:
        result = "".join(p[0].upper()+p[1:] for p in parts[:2])
    return result if 1 < len(result) <= 18 else ""

def context(project):
    s = project.get("settings", {})
    product = compact(s.get("product"), 38) or "produk ini"
    problem = clean(s.get("problem"))
    transcript = " ".join(clean(c.get("text")) for c in project.get("cues", [])[:200])
    reference = clean(s.get("reference_script"))[:12000]
    category = next(((cat,group) for pattern,cat,group in CATEGORIES if re.search(r"\b(?:"+pattern+r")\b", product, re.I)), None)
    if not category:
        category = next(((cat,group) for pattern,cat,group in CATEGORIES if re.search(r"\b(?:"+pattern+r")\b", problem+" "+transcript[:2000], re.I)), None)
    topic = None
    # Prefer user's declared problem, then actual reviewed narration. A script
    # may refine a known category, but cannot introduce unrelated claims.
    for source in (problem, transcript, reference if category else ""):
        for pattern,t,phrase,group in TOPICS:
            if re.search(r"\b(?:"+pattern+r")\b",source,re.I):
                if category and group != category[1] and source != problem:
                    continue
                if t == "RambutLepek" and category and category[1] != "PerawatanRambut" and not re.search("rambut",source,re.I):
                    continue
                topic=(t,phrase);break
        if topic:break
    issue = topic[1] if topic else ""
    # For other domains, preserve short problem wording instead of inventing a benefit.
    if not issue and 4 <= len(problem) <= 32 and not re.search(r"\b(garansi|pasti|100%|diskon|sembuh|menyembuhkan|termurah)\b",problem,re.I):
        issue=problem.lower().rstrip("?")
    tags=[]
    def add(value):
        t=tag(value)
        if t and not any(t.casefold()==x.casefold() for x in tags):
            tags.append(t)
    add(product)
    if category:add(category[0])
    if topic:add(topic[0])
    if category:add(category[1])
    if not topic and issue:
        words=[w for w in re.findall(r"[^\W_]+",issue) if w.lower() not in STOPWORDS and len(w)>2]
        if words:add(" ".join(words[:2]))
    # Universal product-discovery context (not trending tags).
    for t in ("ReviewProduk", "InfoProduk", "BelanjaCerdas", "PilihanProduk", "PertimbanganBeli"):
        if len(tags)>=5:break
        add(t)
    return product, issue, tags[:5], s.get("framework","AIDA")

def candidates(project):
    product, issue, tags, framework = context(project)
    suffix="\n\n"+" ".join("#"+t for t in tags)
    budget=MAX_CHARS-len(suffix)
    p=compact(product,min(30,max(10,budget-18))) or "produk ini"
    q=compact(issue,25) if issue else ""
    categories = {
        "Curiosity":[f"{q.capitalize()}? Apa yang perlu diperhatikan?" if q else f"Penasaran sama {p}? Yuk, lihat dulu.",f"Kenapa {p} menarik? Cek videonya.",f"Apa yang perlu tahu soal {p}?",f"Sudah kenal {p}?"],
        "Problem":[f"{q.capitalize()}? Kenali {p} dulu." if q else "",f"Lagi cari solusi soal {q}? Cek ini." if q else "",f"Kalau {q} jadi masalah, lihat ini." if q else "",f"Cek {p} sebelum memilih."],
        "Relatable":[f"Familiar dengan masalah {q}? Yuk, cek ini." if q else f"Bingung pilih {p}? Lihat dulu.",f"Kalau lagi pilih {p}, pasti banyak pertimbangan.",f"Pernah penasaran sama {p}?",f"Masih cari {p} yang cocok?"],
        "Educational":[f"Sebelum beli {p}, kenali dulu produknya.",f"Yuk, kenali {p} sebelum checkout.",f"Info singkat tentang {p}.",f"Kenali {p} lebih dekat."],
        "Soft Selling":[f"Lagi cari {p}? Cek detailnya dulu.",f"Masukkan {p} ke daftar pertimbangan.",f"Tertarik {p}? Cek di keranjang.",f"Cek {p} kalau sesuai kebutuhan."],
        "Objection":[f"Masih ragu soal {p}? Lihat ini dulu.",f"Sebelum checkout {p}, cek detailnya.",f"Ragu pilih {p}? Kenali dulu.",f"Pertimbangkan {p} sebelum beli."],
    }
    order={"AIDA":["Curiosity","Soft Selling","Educational","Relatable","Objection","Problem"],
           "PAS":["Problem","Relatable","Objection","Curiosity","Educational","Soft Selling"],
           "BAB":["Relatable","Educational","Problem","Curiosity","Soft Selling","Objection"]}.get(framework, list(categories))
    # Interleave POVs; each variant is whole, never sliced mid-sentence or hashtag.
    out=[]
    for i in range(4):
        for pov in order:
            if pov=="Problem" and not q:continue
            caption=categories[pov][i]
            if caption and len(caption)<=budget:
                out.append({"pov":pov,"text":caption+suffix})
    if not out:
        out=[{"pov":"Curiosity","text":"Cek produknya."+suffix},{"pov":"Educational","text":"Kenali dulu."+suffix}]
    # Ensure enough distinct alternatives even with a very long product name.
    for pov,caption in (("Curiosity","Penasaran? Cek videonya."),("Educational","Kenali produknya dulu."),("Soft Selling","Cek sebelum checkout.")):
        if len(caption)<=budget:out.append({"pov":pov,"text":caption+suffix})
    return out

def _choose(project, used, other=None, prefer_different_pov=False):
    options=[c for c in candidates(project) if not other or c["text"]!=other["text"]]
    fresh=[c for c in options if c["text"] not in used]
    if prefer_different_pov and other:
        distinct=[c for c in fresh if c["pov"]!=other["pov"]]
        if distinct:return dict(distinct[0])
    if fresh:return dict(fresh[0])
    if prefer_different_pov and other:
        distinct=[c for c in options if c["pov"]!=other["pov"]]
        if distinct:options=distinct
    # Once exhausted, choose least recently used instead of repeating immediately.
    return dict(min(options,key=lambda c:max((i for i,t in enumerate(used) if t==c["text"]),default=-1)))

def ensure(project):
    """Initialize only after first successful output. Return whether created."""
    if not project.get("outputs") or project.get("publishing"):return False
    a=_choose(project,[])
    b=_choose(project,[a["text"]],a,True)
    project["publishing"]={"suggestions":[dict(a,revision=1),dict(b,revision=1)],
                           "history":[a["text"],b["text"]]}
    return True

def regenerate(project, slot=None):
    record=project["publishing"]
    items=record["suggestions"]
    history=list(record.get("history",[]))
    # Current drafts are also excluded from immediate reuse.
    history.extend(x["text"] for x in items)
    for idx in range(2) if slot is None else [slot]:
        next_item=_choose(project,history,items[1-idx],True)
        items[idx]=dict(next_item,revision=items[idx]["revision"]+1)
        history.append(next_item["text"])
    record["history"]=history[-HISTORY_LIMIT:]

def view(project):
    return {"suggestions":[dict(x) for x in project["publishing"]["suggestions"]],
            "max_chars":MAX_CHARS}
