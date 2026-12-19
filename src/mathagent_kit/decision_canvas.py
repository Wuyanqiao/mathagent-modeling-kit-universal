"""One physical layout, drawn as vector PDF and editable Word / PowerPoint shapes.

Dimensions are points. The bar and plan views use the actual estimates, without
screen-dependent scaling or aspect corrections. Text wraps before rendering.
"""
from __future__ import annotations

from functools import lru_cache
from io import BytesIO
import math

from .editorial import GENRES

NAVY="173244"
BLACK="1B2B33"
QUIET="42596A"
SEA="00665F"
ALERT="973F24"
TINT="E4F1EF"
LINE="A8BAC0"

FONTS={"sans":("helv","Arial",False),"bold":("hebo","Arial",True),
       "serif":("tiro","Times New Roman",False),"title":("tibo","Times New Roman",True)}


class NoSpace(ValueError):
    pass


@lru_cache(maxsize=4)
def _font(name):
    import fitz
    return fitz.Font(fontname=FONTS[name][0])


def _latin(s):
    # Reproducible in the four standard Latin fonts. Reject missing glyphs instead of emitting '?'.
    s=" ".join(s.split())
    if not s or any(ord(c)<32 or 126<ord(c)<160 or ord(c)>255 for c in s):
        raise ValueError(f"英文简报请用可印刷的 Latin-1 文字和单位。需转换的文字为 {s[:100]}")
    return s


def _measure(s,font,size):
    return _font(font).text_length(s,fontsize=size)


def _wrap(s,font,size,limit):
    lines=[]
    line=""
    for word in _latin(s).split():
        trial=line+" "+word if line else word
        if line and _measure(trial,font,size)>limit:
            lines.append(line)
            line=word
        else:
            line=trial
        if _measure(line,font,size)>limit:
            raise NoSpace(f"单词过长，请缩短 {word[:36]}。")
    lines.append(line)
    return lines


class Page:
    def __init__(self,stock):
        self.width,self.height=(612.,792.) if stock=="Letter" else (595.28,841.89)
        self.objects=[]
        self.left=44
        self.right=self.width-self.left
        self.span=self.right-self.left

    def rect(self,x,y,w,h,color):
        if min(w,h)<=0:
            raise ValueError("尺寸不能为零。")
        self.objects.append(dict(kind="box",x=x,y=y,w=w,h=h,color=color))

    def text(self,x,y,w,s,size=12,*,font="sans",color=BLACK,lead=None,max_lines=6,align="left"):
        size=round(2*size)/2
        lines=_wrap(s,font,size,max(1,w*.956-2))
        if len(lines)>max_lines:
            raise NoSpace(f"超过 {max_lines} 行，请精简 {s[:50]}。")
        lead=round(2*(lead or size*1.34))/2
        h=lead*len(lines)
        self.objects.append(dict(kind="text",x=x,y=y,w=w,h=h,color=color,lines=lines,
                                 size=size,lead=lead,font=font,align=align))
        return y+h

    def check(self):
        texts=[]
        for obj in self.objects:
            x,y,w,h=(obj[k] for k in "xywh")
            if not all(map(math.isfinite,(x,y,w,h))) or min(x,y)<14 or x+w>self.width-14 or y+h>self.height-14:
                raise NoSpace("可印刷范围不足，缩短内容。")
            if obj["kind"]=="text":
                for a,b,r,t in texts:
                    if max(x,a)<min(x+w,r)-.2 and max(y,b)<min(y+h,t)-.2:
                        raise NoSpace("文字块相交，精简标题、标签或正文。")
                texts.append((x,y,x+w,y+h))


def _comparison(p,y,v,facts):
    y=p.text(p.left,y,p.span,v["label"],12,font="bold",color=SEA,max_lines=1)+10
    items=v["items"]
    cap=max(facts[row["fact"]]["value"] for row in items)
    labels=[facts[row["fact"]]["label"] for row in items]
    last=max(84,max(_measure(s,"bold",11.5) for s in labels)*1.08+5)
    names=max(95,max(_measure(row["label"],"sans",11.5) for row in items)*1.08+6)
    span=p.span-last-names-24
    if span<130:
        raise NoSpace("条形标签过长。")
    start=p.left+names+9
    p.rect(start-1,y-2,1,len(items)*25-5,QUIET)
    for i,row in enumerate(items):
        value=facts[row["fact"]]["value"]
        p.text(p.left,y,names,row["label"],11.5,max_lines=1)
        if value:
            length=span*(value/cap)
            if length<.75:
                raise NoSpace("跨度过大，最短的条形无法辨认。请直接列出数值。")
            p.rect(start,y+3,length,10,(NAVY,SEA,QUIET)[i])
        p.text(p.right-last,y,last,labels[i],11.5,font="bold",color=NAVY,align="right",max_lines=1)
        y+=25
    return y


def _plan(p,y,v,facts):
    y=p.text(p.left,y,p.span,v["label"],12,font="bold",color=SEA,max_lines=1)+12
    w,h=(facts[v[k]] for k in ("width","depth"))
    margin=max(82,_measure(h["label"],"bold",11)*1.1+8)
    scale=min((p.span-margin-12)/w["value"],107/h["value"])
    width=w["value"]*scale
    depth=h["value"]*scale
    if min(width,depth)<22:
        raise NoSpace("实际长宽比超出有限版面，请单独绘制带标尺的详图。")
    x=p.left+(p.span-width-margin-12)/2
    p.rect(x,y,width,depth,TINT)
    for a in (y,y+depth):
        p.rect(x,a,width,.9,SEA)
    for a in (x,x+width):
        p.rect(a,y,.9,depth,SEA)
    left=x
    for j,key in enumerate(v["bays"]):
        span=facts[key]["value"]*scale
        if j>0:
            p.rect(left,y,.8,depth,SEA)
        p.text(left+1,y+depth/2-7,span-2,facts[key]["label"],10.5,font="bold",
               color=SEA,align="center",max_lines=1)
        left+=span
    x0=x+width+10
    y0=y+depth+10
    p.rect(x0,y,.8,depth,QUIET)
    p.rect(x,y0,width,.8,QUIET)
    for a in (y,y+depth):
        p.rect(x0-3,a,7,.8,QUIET)
    for a in (x,x+width):
        p.rect(a,y0-3,.8,7,QUIET)
    p.text(x0+6,y+depth/2-7,margin-4,h["label"],11,font="bold",color=NAVY,max_lines=1)
    p.text(x+width/2-60,y0+4,120,w["label"],11,font="bold",color=NAVY,max_lines=1,align="center")
    return y0+21


def _compose(design,body,space):
    prefs=design["preference"]
    c=design["content"]
    kind=prefs["genre"]
    p=Page(prefs["stock"])
    l,w=p.left,p.span
    letter=kind=="letter"
    accent=NAVY if letter else ALERT if kind=="risk" else SEA
    p.rect(l,34,w,2.5,accent)
    y=p.text(l,46,212,GENRES[kind].upper(),10,font="bold",color=accent,max_lines=1)
    y=max(y,p.text(l+216,45,w-216,prefs["audience"],11,font="sans",color=QUIET,
                   max_lines=2,align="right"))+space*1.15
    y=p.text(l,y,w,c["title"],body+15,font="title",color=NAVY,lead=body+18,max_lines=2)+space*.6
    if letter:
        y=p.text(l,y,w,"Dear "+prefs["audience"]+",",body+1.5,font="serif",max_lines=2)+space*.6
    y=p.text(l,y,w,c["opening"],body+2,font="serif",color=NAVY,max_lines=4)+space
    if "exhibit" in c:
        v=c["exhibit"]
        p.rect(l,y,w,.75,LINE)
        y=(_comparison if v["type"]=="compare" else _plan)(p,y+space*.82,v,design["facts"])+space*.78
    side={
        "memo":("When","Evidence","Revisit if"),
        "letter":("When","Why","If this fails"),
        "engineering":("Use case","Basis","Stop rule"),
        "policy":("Scope","Evidence","Safeguard"),
        "risk":("Trigger","Signal","Fallback")
    }[kind]
    if letter:
        for action in c["actions"]:
            y=p.text(l,y,w,action["instruction"],body+2,font="title",color=NAVY,max_lines=3)+7
            y=p.text(l,y,w," ".join(action[k] for k in ("condition","reason","fallback")),
                     body+1.5,font="serif",max_lines=9)+space
    else:
        for row in c["actions"]:
            p.rect(l,y,w,.75,LINE)
            y+=space*.75
            y=p.text(l,y,w,row["instruction"],body+5,font="title",color=NAVY,max_lines=2)+space*.64
            for j,field in enumerate(("condition","reason","fallback")):
                color=ALERT if j==2 else accent
                h=p.text(l,y+1,82,side[j],10.5,font="bold",color=color,max_lines=1)
                y=max(h,p.text(l+87,y,w-87,row[field],body,max_lines=5))+space*.4
            y+=space*.45
    if letter:
        y=p.text(l,y,w,c["limits"],body+1.5,font="serif",max_lines=5)+space*.9
        y=p.text(l,y,w,c["closing"],body+1.5,font="serif",color=NAVY,max_lines=4)+space
    else:
        tag={"memo":"Decision boundary","engineering":"Design limit","policy":"Policy limit",
             "risk":"Uncertainty"}[kind]
        p.rect(l,y,w,.8,accent)
        y=p.text(l,y+space*.7,w,tag.upper(),10,font="bold",color=accent)+5
        y=p.text(l,y,w,c["limits"],body-.5,color=QUIET,max_lines=4)
    if y>p.height-32:
        raise NoSpace("文字与图超出一页。请保留一条主要行动，或压缩表述。")
    p.check()
    return p


def compose(design):
    error=None
    for size,gap in ((13.5,24),(13,20),(12.5,16),(12,13),(11.5,11),(11,10)):
        try:
            return _compose(design,size,gap)
        except NoSpace as exc:
            error=exc
    raise error


def draw_pdf(sheet):
    import fitz
    with fitz.open() as doc:
        page=doc.new_page(width=sheet.width,height=sheet.height)
        for o in sheet.objects:
            c=tuple(x/255. for x in bytes.fromhex(o["color"]))
            x,y,w,h=(o[k] for k in "xywh")
            if o["kind"]=="box":
                page.draw_rect(fitz.Rect(x,y,x+w,y+h),fill=c,color=None,width=0)
            else:
                font,size=o["font"],o["size"]
                for j,s in enumerate(o["lines"]):
                    spare=w-_measure(s,font,size)
                    dx=spare*{"left":0,"center":.5,"right":1}[o["align"]]
                    base=y+(j+.5)*o["lead"]+.32*size
                    page.insert_text((x+dx,base),s,fontname=FONTS[font][0],fontsize=size,color=c)
        doc.set_metadata({})
        return doc.tobytes(garbage=4,deflate=True,no_new_id=True)


def _clean(document):
    props=document.core_properties
    for key in ("title","author","last_modified_by","comments","subject","keywords","category"):
        setattr(props,key,"")


def draw_slides(sheet):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_AUTO_SIZE,MSO_ANCHOR,PP_ALIGN
    from pptx.util import Pt
    prs=Presentation()
    prs.slide_width=Pt(sheet.width)
    prs.slide_height=Pt(sheet.height)
    _clean(prs)
    slide=prs.slides.add_slide(prs.slide_layouts[6])
    align={"left":PP_ALIGN.LEFT,"center":PP_ALIGN.CENTER,"right":PP_ALIGN.RIGHT}
    for o in sheet.objects:
        dims=[Pt(o[k]) for k in "xywh"]
        rgb=RGBColor.from_string(o["color"])
        if o["kind"]=="box":
            shape=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,*dims)
            shape.fill.solid()
            shape.fill.fore_color.rgb=rgb
            shape.line.fill.background()
            shape.shadow.inherit=False
        else:
            shape=slide.shapes.add_textbox(*dims)
            tf=shape.text_frame
            tf.auto_size=MSO_AUTO_SIZE.NONE
            tf.word_wrap=False
            tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
            tf.vertical_anchor=MSO_ANCHOR.MIDDLE
            para=tf.paragraphs[0]
            para.alignment=align[o["align"]]
            para.space_after=para.space_before=Pt(0)
            para.line_spacing=Pt(o["lead"])
            _,typeface,bold=FONTS[o["font"]]
            for j,s in enumerate(o["lines"]):
                if j:
                    para.add_line_break()
                run=para.add_run()
                run.text=s
                run.font.name=typeface
                run.font.bold=bold
                run.font.size=Pt(o["size"])
                run.font.color.rgb=rgb
    data=BytesIO()
    prs.save(data)
    return data.getvalue()


def draw_word(sheet):
    """Editable anchored Word shapes, never a flattened picture of the page."""
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt
    from lxml import etree as xml
    doc=Document()
    _clean(doc)
    section=doc.sections[0]
    section.page_width=Pt(sheet.width)
    section.page_height=Pt(sheet.height)
    section.left_margin=section.right_margin=Pt(20)
    section.top_margin=section.bottom_margin=Pt(20)
    anchor=doc.add_paragraph()
    anchor.paragraph_format.line_spacing=Pt(1)
    anchor.paragraph_format.space_after=Pt(0)
    vml="urn:schemas-microsoft-com:vml"

    def tag(parent,local,**attrs):
        child=OxmlElement("w:"+local)
        for name,value in attrs.items():
            child.set(qn("w:"+name),str(value))
        parent.append(child)
        return child

    for i,o in enumerate(sheet.objects):
        x,y,w,h=(o[k] for k in "xywh")
        box=o["kind"]=="box"
        pict=tag(anchor.add_run()._r,"pict")
        style=(f"position:absolute;margin-left:{x:.2f}pt;margin-top:{y:.2f}pt;"
               f"width:{w:.2f}pt;height:{(h if box else h+2):.2f}pt;z-index:{i+1};"
               "mso-position-horizontal-relative:page;mso-position-vertical-relative:page;"
               "mso-wrap-style:none;v-text-anchor:top")
        rect=xml.SubElement(pict,f"{{{vml}}}rect",nsmap={"v":vml},id=f"Element{i+1}",style=style,
                            stroked="f",filled="t" if box else "f")
        if box:
            rect.set("fillcolor","#"+o["color"])
            continue
        tb=xml.SubElement(rect,f"{{{vml}}}textbox",inset="0,0,0,0",
                          style="mso-fit-shape-to-text:false")
        content=tag(tb,"txbxContent")
        p=tag(content,"p")
        pr=tag(p,"pPr")
        tag(pr,"snapToGrid",val=0)
        tag(pr,"spacing",before=0,after=0,line=int(o["lead"]*20),lineRule="exact")
        tag(pr,"jc",val=o["align"])
        r=tag(p,"r")
        fmt=tag(r,"rPr")
        _,typeface,bold=FONTS[o["font"]]
        tag(fmt,"rFonts",ascii=typeface,hAnsi=typeface,cs=typeface,eastAsia=typeface)
        tag(fmt,"b",val=int(bold))
        tag(fmt,"noProof")
        tag(fmt,"color",val=o["color"])
        tag(fmt,"sz",val=int(o["size"]*2))
        for j,s in enumerate(o["lines"]):
            if j:
                tag(r,"br")
            tag(r,"t").text=s
    data=BytesIO()
    doc.save(data)
    return data.getvalue()


def proofs(pdf,sheet):
    import fitz
    with fitz.open(stream=pdf,filetype="pdf") as doc:
        page=doc[0]
        words=" ".join(page.get_text().split())
        missing=[s for o in sheet.objects for s in o.get("lines",()) if s not in words]
        if missing:
            raise ValueError(f"PDF 读回不全，请核实字体和行距。{missing[:3]}")
        options=dict(matrix=fitz.Matrix(2,2),alpha=False)
        return {"proof.png":page.get_pixmap(**options).tobytes("png"),
                "gray.png":page.get_pixmap(colorspace=fitz.csGRAY,**options).tobytes("png")}


def render(design):
    sheet=compose(design)
    pdf=draw_pdf(sheet)
    artifacts=proofs(pdf,sheet)
    formats=design["preference"]["formats"]
    for ext in formats:
        if ext=="pdf":
            artifacts["decision.pdf"]=pdf
        elif ext=="docx":
            artifacts["decision.docx"]=draw_word(sheet)
        else:
            artifacts["decision.pptx"]=draw_slides(sheet)
    return artifacts
