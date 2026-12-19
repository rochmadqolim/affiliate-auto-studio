"""ASS subtitle layout on render timeline; never modifies reviewed cues."""
import re
from .visual_templates import SubtitleStyle
from .visual_fonts import font

def color(hexcolor,opacity=100):
    r,g,b=hexcolor[1:3],hexcolor[3:5],hexcolor[5:7]
    return f"&H{round(255*(1-opacity/100)):02X}{b}{g}{r}&"

def style_rows(config):
    c=SubtitleStyle.model_validate(config)
    bold=-1 if c.weight=="bold" else 0
    italic=-1 if c.italic else 0
    def row(name,primary,outline,back,border,stroke,shadow):
        return f"Style: {name},{c.font},{c.size},{primary},{color(c.secondary)},{outline},{back},{bold},{italic},0,0,100,100,0,0,{border},{stroke},{shadow},7,0,0,0,1\n"
    return (row("Visual",color(c.primary),color("#121218"),color("#000000",65),1,c.stroke,c.shadow)
            +row("VisualBox",color(c.active),color(c.background,c.opacity),color("#000000",0),3,max(4,c.stroke),0)
            +row("VisualBackground",color(c.background,c.opacity),color(c.background,c.opacity),color(c.background,c.opacity),3,5,0))

def chunks(tokens,c,f,maxwidth):
    """Layout groups in original token order; oversized single tokens shrink later."""
    result=[]; lines=[]; line=[]; count=0
    def width(v): return f.getlength(" ".join(tokens[i] for i in v))*1.10
    for i in range(len(tokens)):
        if count>=c.max_words or (line and width(line+[i])>maxwidth and len(lines)+1>=c.max_lines):
            if line:lines.append(line)
            result.append(lines); lines=[];line=[];count=0
        if line and width(line+[i])>maxwidth:
            lines.append(line);line=[]
        line.append(i);count+=1
    if line:lines.append(line)
    if lines:result.append(lines)
    return result

def animation(c,duration,x,y):
    ms=max(1,int(duration*1000)); a=min(120,max(1,ms//3)); b=min(ms,a*2)
    if c.animation=="slide": return rf"\move({x},{y+14},{x},{y},0,{a})"
    s=rf"\pos({x},{y})"
    if c.animation=="fade":return s+rf"\fad({a},{a})"
    if c.animation=="pop":return s+rf"\fscx80\fscy80\t(0,{a},\fscx100\fscy100)"
    if c.animation=="bounce":return s+rf"\fscx85\fscy85\t(0,{a},\fscx108\fscy108)\t({a},{b},\fscx100\fscy100)"
    if c.animation=="scale":return s+rf"\fscx92\fscy92\t(0,{a},\fscx100\fscy100)"
    return s

def emit_visual(cue,config,event):
    from .creative import word_intervals,safe_text
    c=SubtitleStyle.model_validate(config)
    tokens=cue["text"].split()
    if not tokens:return
    f=font(c.font,c.weight,c.italic,c.size)
    maxwidth=min(972,int(1080*c.width/100))-2*(c.stroke+c.shadow+12)
    if c.effect=="single": groups=[[[i]] for i in range(len(tokens))]
    elif c.effect in {"impact","split"}:
        # Force a two-level hierarchy without reordering spoken words.
        groups=[]
        for i in range(0,len(tokens),min(c.max_words,6)):
            ids=list(range(i,min(i+min(c.max_words,6),len(tokens))))
            groups.append([ids[:-1],ids[-1:]] if len(ids)>1 and c.max_lines>1 else [ids])
    else:groups=chunks(tokens,c,f,maxwidth)
    intervals=word_intervals(cue)
    index_group={i:g for g,lines in enumerate(groups) for line in lines for i in line}
    timeline=[]; current=0
    for a,b,i in intervals:
        if i>=0:current=index_group[i]
        timeline.append((a,b,i,current))
    if c.mode=="phrase" and c.effect!="single":
        merged=[]
        for a,b,i,g in timeline:
            if merged and merged[-1][3]==g:merged[-1]=(merged[-1][0],b,-1,g)
            else:merged.append((a,b,-1,g))
        timeline=merged
    keywords=set(cue.get("keywords",[]))
    for a,b,active,g in timeline:
        if c.effect=="single" and active<0:continue
        lines=groups[g]
        # Keep a margin for outline, shadow, slide and bounce at all positions.
        size=c.size
        while size>10:
            f=font(c.font,c.weight,c.italic,size)
            widths=[f.getlength(" ".join(tokens[i] for i in line))*1.10 for line in lines]
            if max(widths)<=maxwidth:break
            size-=2
        if max(widths)>maxwidth: raise ValueError("Token subtitle terlalu panjang untuk max width. Perlebar layout.")
        step=int(size*1.23)+c.spacing
        height=len(lines)*step
        margin=36+c.stroke+c.shadow
        y=int(max(margin,min(1920-margin-height-20,1920*c.y/100-height/2)))
        for line_no,(line,w) in enumerate(zip(lines,widths)):
            line_size=size
            if c.effect in {"impact","split"} and len(lines)>1 and line_no==0:
                line_size=max(10,round(size*.61))
                w*=line_size/size
            anchor=1080*c.x/100
            x=anchor if c.align=="left" else anchor-w if c.align=="right" else anchor-w/2
            if c.effect=="split" and len(lines)>1:
                x=margin+35 if line_no==0 else 1080-margin-35-w
            x=int(max(margin,min(1080-margin-w,x)))
            if c.effect=="banner":
                # ASS drawing coordinates; a full-width band, not a per-word box.
                left=max(24,x-24); right=min(1056,x+int(w)+24)
                event(a,b,"Visual",r"{\an7\pos("+f"{left},{y-8}"+r")\p1\bord0\shad0\1c"+color(c.background,c.opacity)+r"}m 0 0 l "+f"{right-left} 0 {right-left} {step} 0 {step}"+r"{\p0}",0)
            # Use a separate event per line for real line spacing. All styles share
            # exactly the same alignment/position; libass handles actual word box.
            if c.opacity and c.effect not in {"box","banner"}:
                txt=safe_text(" ".join(tokens[i] for i in line))
                event(a,b,"VisualBackground",r"{\an7\fs"+str(size)+animation(c,b-a,x,y)+r"\1a&HFF&}"+txt,0)
            if c.effect=="box":
                # Render each token at its own measured anchor. The active token
                # uses libass BorderStyle 3, so the box follows the actual glyph.
                offset=0.
                for i in line:
                    event(a,b,"VisualBox" if i==active else "Visual",
                          r"{\an7\fs"+str(size)+animation(c,b-a,int(x+offset),y)+"}"+safe_text(tokens[i]),1)
                    offset+=f.getlength(tokens[i]+" ")*1.10
                y+=step
                continue
            parts=[]
            for i in line:
                col=c.primary
                if c.effect!="plain":
                    if i==active:col=c.active
                    elif c.effect in {"impact","split"} and line_no==len(lines)-1:col=c.active
                    elif c.effect=="editorial" and re.sub(r"[^\w]","",tokens[i].lower()) in keywords:col=c.secondary
                tag=r"\1a&H00&\3a&H00&\4a&H59&"
                parts.append(r"{\1c"+color(col)+tag+"}"+safe_text(tokens[i]))
            event(a,b,"Visual",r"{\an7\fs"+str(line_size)+animation(c,b-a,x,y)+"}"+" ".join(parts),1)
            y+=step
