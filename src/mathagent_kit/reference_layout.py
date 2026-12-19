"""Local page evidence for a reference paper. Never emit spans or caption text.

No Javascript, linked objects, shell commands, active PDF actions or external
services. Embedded text is a measurement, not an instruction. Only numeric
geometry and labels from the closed vocabulary may leave this module.
"""
from __future__ import annotations

from collections import Counter,defaultdict
from dataclasses import dataclass
import math
import re
from statistics import median
import unicodedata

_CN=r"[零一二三四五六七八九十百]+"
_TOP=re.compile(r"^(?:"+_CN+r"[、.．]|第\s*(?:"+_CN+r"|\d+)\s*[章节篇部分]|(?:chapter|section)\s+[A-Z\d]+\b)",re.I)
_DEC=re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,4})(?:[.、．]\s*|\s+|(?=[\u4e00-\u9fff]))\s*(?=[^\d\s])")
_CAP=re.compile(r"^(图|表|figure|table|fig\.?)\s*([A-Za-z]?\d{1,3}(?:[.-]\d{1,3})?)",re.I)
_REF=re.compile(r"(图|表|\bfigure|\btable|\bfig\.?)\s*([A-Za-z]?\d{1,3}(?:[.-]\d{1,3})?)",re.I)
_NUM=re.compile(r"^\(\s*(?:[A-Z]\.?)?\d{1,3}(?:[.-]\d{1,3})?[a-z]?\s*\)$",re.I)
_INDEX=re.compile(r"(?:\.{3}|(?:\.\s+){4}|…{2})\s*\d+\s*$")
_LABEL=re.compile(r"^(?:\d{1,3}(?:\.\d+){0,4}\.?|[A-Z](?:\.\d+)+|附录\s*[A-Z]?|"
                  r"(?:图|表|fig(?:ure)?\.?|table)\s*[A-Z]?\d+(?:[.-]\d+)?|摘|目|符号|[一二三四五六七八九十]+、)$",re.I)
_SPECIAL={
    "abstract":r"摘要|abstract|summary(?:\s+sheet)?|executive summary",
    "introduction":r"引言|introduction",
    "notation":r"符号(?:说明|表)|nomenclature|notation|list of symbols",
    "assumptions":r"模型假设|assumptions|model assumptions",
    "references":r"参考文献|references|bibliography",
    "appendix":r"附录|appendices|appendix",
    "disclosure":r"(?:ai|人工智能)(?:工具)?(?:使用)?(?:声明|说明|报告)|(?:report on )?use of (?:generative )?ai(?: tools)?",
    "conclusion":r"结论|conclusion[s]?|总结",
    "memo":r"memo(?:randum)?|letter|备忘录|建议书",
}
_HEADER=re.compile(r"(?i)^(?:team\s*(?:control number|#)|page\s*\d+\s*(?:of|/)\s*\d+|第\s*\d+\s*页)")
_MONO=re.compile(r"consolas|mono|courier|code|typewriter|(?:^|-)tt",re.I)
_BLACK=re.compile(r"heavy|黑体|hei(?:ti)?$|bold|(?:^|-)(?:black|demi)",re.I)
_REF_ID=re.compile(r"^([A-Z])(?:\.\d+)+\s")
_ANCHOR=re.compile(r"(?:问题|第)\s*(?:[一二三四五六七八九十]+|\d+)(?:问)?|\b(?:task|problem|part|question)\s*[1-9A-F]\b",re.I)


def _normalized(s):
    return re.sub(r"\s+"," ",unicodedata.normalize("NFKC",s)).strip()


@dataclass(frozen=True)
class Row:
    page:int
    x:float
    y:float
    right:float
    bottom:float
    size:float
    bold:bool
    mono:bool
    mathfont:bool
    text:str

    @property
    def middle(self):
        return (self.x+self.right)/2


def _part(page,line):
    spans=[v for v in line["spans"] if v["text"].strip() and v.get("alpha",255)>0 and v.get("size",0)>0]
    text=_normalized("".join(v["text"] for v in line["spans"] if v.get("alpha",255)>0))
    if not spans or not text or line.get("dir",(1,0))[0]<.96:
        return
    n=sum(len(v["text"]) for v in spans)
    def count(test):
        return sum(len(v["text"]) for v in spans if test(v))
    size=Counter()
    for v in spans:
        size[round(v["size"]*2)/2]+=len(v["text"])
    bold=count(lambda v:v["flags"] & 16 or _BLACK.search(v["font"]))>=n*.45
    mono=count(lambda v:v["flags"] & 8 or _MONO.search(v["font"]))>=n*.65
    formula=any(re.search(r"CM(?:MI|SY|EX)|Math|Symbol",v["font"],re.I) for v in spans)
    return Row(page,*line["bbox"],size.most_common(1)[0][0],bold,mono,formula,text)


def _join(lines):
    """Reunite left enumeration labels with titles split by PDF engines."""
    out=[]
    for line in lines:
        if out:
            prev=out[-1]
            scale=max(1,prev.size,line.size)
            if (_LABEL.fullmatch(prev.text) and abs(prev.y-line.y)<.28*scale
                    and -.15*scale<=line.x-prev.right<=3*scale and
                    (prev.bold or line.bold or not line.text[0].isdigit())):
                joiner="" if prev.text in ("摘","目") else " "
                out[-1]=Row(line.page,prev.x,min(prev.y,line.y),line.right,max(prev.bottom,line.bottom),
                    max(line.size,prev.size),prev.bold or line.bold,prev.mono and line.mono,
                    prev.mathfont or line.mathfont,prev.text+joiner+line.text)
                continue
        out.append(line)
    return out


def _headers(all_lines,sizes):
    """Find repeated running heads only in the outer bands."""
    lookup=defaultdict(set)
    for row in all_lines:
        h=sizes[row.page][1]
        if row.y<.08*h or row.y>.93*h:
            lookup[re.sub(r"\d+","#",row.text)].add(row.page)
    threshold=max(3,math.ceil(.15*len(sizes)))
    return {s for s,n in lookup.items() if len(n)>=threshold}


def _read(doc):
    import pymupdf as pdf
    sizes={}
    lines=[]
    scan=[]
    for p in doc:
        number=p.number+1
        w,h=p.cropbox.width,p.cropbox.height
        sizes[number]=(w,h)
        parts=[]
        flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES
        for b in p.get_text("dict",flags=flags)["blocks"]:
            for line in b.get("lines",[]):
                row=_part(number,line)
                if row and row.y>=-2 and row.bottom<h+2 and row.x>=-2 and row.right<=w+2:
                    parts.append(row)
        joined=_join(parts)
        count=sum(len(r.text) for r in joined if not _HEADER.search(r.text))
        if count<48 or p.rotation:
            scan.append(number)
        lines.extend(sorted(joined,key=lambda r:(round(r.y,1),r.x)))
    heads=_headers(lines,sizes)
    def keep(row):
        h=sizes[row.page][1]
        if _HEADER.search(row.text):
            return False
        if row.y<.08*h or row.y>.93*h:
            if row.text.isdigit() or re.sub(r"\d+","#",row.text) in heads:
                return False
        return True
    return [r for r in lines if keep(r)], sizes,scan


def _body(lines):
    votes=Counter()
    for r in lines:
        if r.size<7 or r.mono or r.mathfont or r.bold or len(r.text)<8:
            continue
        votes[r.size]+=min(len(r.text),75)
    if not votes:
        votes.update(r.size for r in lines if r.size>=6 and not r.mono)
    return votes.most_common(1)[0][0] if votes else 11.


def _exact(text):
    s=_normalized(text).strip(" :.-")
    if re.search("[一-龥]",s):
        s=s.replace(" ","")
    return next((role for role,pattern in _SPECIAL.items() if re.fullmatch(pattern,s,re.I)),None)


def _index_pages(rows):
    pages=defaultdict(list)
    for row in rows:
        pages[row.page].append(row.text)
    return {i for i,ls in pages.items() if (any(re.fullmatch(r"目\s*录|contents?|table of contents",s,re.I)
                      for s in ls[:6]) and (len(ls)>5 or sum(map(len,ls))<25))
                or sum(bool(_INDEX.search(s)) for s in ls)>=3}


def _candidate(r,w,body,role,appendix,gap):
    if (len(r.text)>150 or r.size<body*.90 or r.mono or _CAP.search(r.text)
            or _INDEX.search(r.text) or re.search(r"[。；;!！,，]$",r.text)):
        return
    s=r.text
    loud=r.bold or r.size>=body*1.065
    center=abs(r.middle-w/2)<w*.055
    edge=r.x<=w*.25
    title=_exact(s)
    if title and (loud or center or gap>=body):
        return 1,role(s) if title=="introduction" else title,"named"
    if _TOP.match(s) and (loud or edge or center):
        return 1,role(s),"numbered"
    if re.match(r"^(?:附录\s*[A-Z]|Appendix\s+[A-Z](?:$|[ .:]))",s,re.I) and (loud or center):
        return 2 if appendix else 1,"appendix","letter"
    if appendix:
        if (m:=_REF_ID.match(s)) and loud:
            return min(6,2+s.split()[0].count(".")),"appendix","letter"
        return
    if m:=_DEC.match(s):
        depth=1+m[1].count(".")
        if loud or (depth>=2 and edge and gap>.45*body and len(s)<70 and not s.endswith(".")):
            return depth,role(s[m.end():]),"numbered"
    if r.page!=1 and loud and (edge or center) and gap>=.45*body and not s.endswith((".",":","?")):
        if (len(s)>2 and (r.page>1 or role(s)!="other") and not re.search(r"^\d+[\W\d]*$|[=∑≈]",s)
                and (role(s)!="other" or (r.bold and r.size>=body*1.10 and r.page>1))):
            return None,role(s),"typography"


def _layout_outline(lines,sizes,body,role,index_pages):
    candidates=[]
    appendix=False
    bottom=defaultdict(float)
    for r in lines:
        if r.page in index_pages:
            continue
        gap=r.y-bottom[r.page]
        bottom[r.page]=max(bottom[r.page],r.bottom)
        found=_candidate(r,sizes[r.page][0],body,role,appendix,gap)
        if not found:
            continue
        level,label,kind=found
        if label=="abstract" and any(z[0].page==r.page and z[2]==label for z in candidates):
            continue
        if level==1:
            appendix=label=="appendix"
        candidates.append((r,level,label,kind))
    # The order of the sizes is learned within this paper. Explicit numbers
    # take precedence when two levels share a face.
    sizes_used=sorted({r.size for r,n,l,k in candidates if n is None},reverse=True)
    headings=[]
    for r,level,label,kind in candidates:
        if level is None:
            level=min(4,1+sizes_used.index(r.size))
        headings.append(dict(page=r.page,level=level,role=label,y=round(r.y,1),evidence=kind,
                             points=r.size,task=bool(_ANCHOR.search(r.text))))
    return headings


def _reconcile(doc,visible,role):
    marks=[]
    invalid=[]
    for number,(level,title,page) in enumerate(doc.get_toc(),1):
        if not (1<=level<=9 and 1<=page<=len(doc)):
            invalid.append(number)
            continue
        title=_normalized(title)
        marks.append(dict(page=page,role=role(title),level=level,evidence="bookmark",
                          task=bool(_ANCHOR.search(title))))
    if not marks:
        return visible,"page_layout",invalid
    # Preserve bookmarks as the author's hierarchy. Supplement only strong
    # missing numbered sections. Cover matter is measured separately.
    queue=defaultdict(list)
    for m in marks:
        queue[m["page"],m["level"]].append(m)
    missing=[]
    for h in visible:
        group=queue[h["page"],h["level"]]
        if group:
            matched=next((m for m in group if m["role"]==h["role"]),group[0])
            group.remove(matched)
            matched.update(evidence="bookmark+layout",y=h["y"],points=h["points"],task=h["task"] or matched["task"])
            if matched["role"]=="other":
                matched["role"]=h["role"]
        elif h["evidence"] in ("numbered","letter"):
            missing.append(h)
    if missing:
        return sorted(marks+missing,key=lambda m:(m["page"],m.get("y",0))),"combined",invalid
    return marks,"bookmarks",invalid


def _page_raster(page):
    """Count ink zones, not words. Do not infer content from blank or scanned text."""
    import numpy as np
    import pymupdf
    scale=min(1.,720/max(1.,page.rect.width,page.rect.height))
    pix=page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),colorspace=pymupdf.csGRAY,alpha=False,annots=False)
    buf=np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.stride)[:,:pix.width]
    mask=buf<210
    by_row=mask.mean(axis=1)
    bands=(by_row>.012).astype(np.int8)
    ratio=float(mask.mean())
    return dict(page=page.number+1,ink_fraction=round(ratio,4),
                horizontal_bands=int(np.sum(np.diff(np.r_[0,bands,0])==1)),
                inspect=bool(ratio>.001 or page.rotation),
                reason="rotation" if page.rotation else ("sparse" if ratio<.02 else "image_or_outlines"))


def _zone_pages(sizes,index,layout,outline):
    # A chapter labelled References is not a signal that all later material
    # belongs to it. E.g. an appendix and AI report have different roles.
    markers=defaultdict(list)
    for v in [*outline,*layout]:
        if v["level"]==1:
            markers[v["page"]].append(v["role"])
    result={}
    prior="body"
    for p in sizes:
        labels=markers[p]
        if p in index:
            result[p]="contents"
            continue
        end=[l for l in labels if l in ("references","appendix","disclosure","memo")]
        if labels and not end:
            prior="body"
        if end:
            prior=end[0]
        result[p]=prior
    return result


def _ref_key(m):
    return ("table" if m[1].lower() in ("表","table") else "figure",m[2].casefold())


def _caps(rows,sizes,body):
    keys=defaultdict(list)
    for r in rows:
        w=sizes[r.page][0]
        m=_CAP.search(r.text)
        if not m or r.size<body*.65:
            continue
        rest=r.text[m.end():]
        centered=abs(r.middle-w*.5)<w*.055
        if not rest and w*.25<r.x<w*.6:
            centered=True
        labelled=bool(re.match(r"^\s*[:.：\-–]\s*\S",rest))
        if rest and not (labelled or rest.startswith(" ") or centered and r.size<body):
            continue
        if not centered and not (labelled or r.bold or r.size<body*.96):
            continue
        if not labelled and len(rest)>35 and re.search(r"[。;；]",rest):
            continue
        keys[_ref_key(m)].append((2*int(labelled)+int(centered),r,centered))
    return {key:max(entries,key=lambda x:x[0])[1:] for key,entries in keys.items()}


def _table_rules(doc,cap,width):
    """Look for an aligned top, header and bottom rule next to the caption."""
    strokes=defaultdict(set)
    for path in doc[cap.page-1].get_cdrawings():
        x,y,x1,y1=path["rect"]
        if x1-x>width*.24 and abs(y1-y)<1.9:
            strokes[round(x/3),round(x1/3)].add(round(y))
    for ys in strokes.values():
        for sign in (-1,1):
            spans=sorted(sign*(y-cap.y) for y in ys if 0<sign*(y-cap.y)<width*.68)
            if len(spans)>=3 and spans[0]<cap.size*4.5 and spans[2]-spans[0]>cap.size:
                return True
    return False


def _exhibits(doc,rows,sizes,caps,denom):
    cites=defaultdict(list)
    cap_rows={item[0] for item in caps.values()}
    refs=0
    vague=0
    for r in rows:
        if r not in cap_rows:
            vague+=int(bool(re.search(r"上图|下图|图中|如下表|(?:figure|chart|table|plot|graph)(?:\s*\([a-z]\))?\s+(?:above|below)\b",r.text,re.I)))
            for match in _REF.finditer(r.text):
                key=_ref_key(match)
                if key in caps:
                    cites[key].append((r.page,r.y))
        if re.search(r"(?:\([a-f]\)|子图|panel [a-f]\b)",r.text,re.I):
            refs+=1
    boxes=[]
    clean_tables=0
    for key,(r,centered) in sorted(caps.items(),key=lambda item:(item[1][0].page,item[1][0].y)):
        first=min(cites[key]) if key in cites else None
        if key[0]=="table" and _table_rules(doc,r,sizes[r.page][0]):
            clean_tables+=1
        boxes.append(dict(page=r.page,kind=key[0],y=round(r.y,1),centered=centered,points=r.size,
                          mention=("before" if first<(r.page,r.y) else "after") if first else "not_detected"))
    count=Counter(k[0] for k in caps)
    return dict(relative_references=vague,figures=count["figure"],tables=count["table"],per_page=round(len(boxes)/denom,3),
                locations=boxes,reference_order=dict(Counter(b["mention"] for b in boxes)),
                possible_panel_labels=refs,three_rule_candidates=clean_tables)


def _math_blocks(rows,sizes,caps,body,denom):
    caprows={r for r,_ in caps.values()}
    numbers=[r for r in rows if r.x>sizes[r.page][0]*.67 and _NUM.fullmatch(r.text)
             and r not in caprows and r.size>=body*.72]
    lines=[]
    for r in rows:
        if r in caprows or r.mono or r.size<body*.7:
            continue
        if not re.search(r"[=≈≡∑∝→≤≥]",r.text) or len(r.text)>116:
            continue
        w=sizes[r.page][0]
        if (abs(r.middle-w/2)<w*.19 and r.x>w*.14 and not re.search(r"[\u4e00-\u9fff]{5}|[A-Za-z]{10}",r.text)
                and not any(m.page==r.page and abs(m.y-r.y)<2.5*body for m in numbers)):
            if not lines or lines[-1].page!=r.page or abs(lines[-1].y-r.y)>1.4*body:
                lines.append(r)
    return dict(numbered=len(numbers),numbered_per_page=round(len(numbers)/denom,3),
                blocks=[dict(page=r.page,y=round(r.y,1),kind="numbered") for r in numbers]+
                      [dict(page=r.page,y=round(r.y,1),kind="display_candidate") for r in lines],
                possible_unnumbered=len(lines),math_font_lines=sum(r.mathfont for r in rows),
                unit_mentions=sum(bool(re.search(r"单位|量纲|\bunits?\b|dimensionless|(?:kg|kWh|m/s|Pa|°[CF])\b",r.text,re.I))
                                  for r in rows))


# Only discourse functions are counted. No specific method, symbol string,
# data value, topic, author, filename or source phrase survives.
_FUNCTIONS={
    "definition":r"定义|记为|令|设为|denot(?:e|ed)|is defined|let us",
    "reason":r"由于|因为|根据|考虑到|because|since|given that|according to",
    "derivation":r"联立|代入|推得|由此|得到|substitut|it follows|deriv(?:e|ed|ing)",
    "finding":r"表明|可见|结果显示|发现|observed|suggests?|show(?:s|ed)?|results? indicate",
    "comparison":r"相比|对比|相较|相对于|compar|relative to|in contrast|versus",
    "transfer":r"沿用|承接|在.{0,8}基础上|继承|保持.{0,5}不变|retain|building on|inherited|same as|previous",
    "revision":r"进一步|改进|修正|重新|放宽|更新|modif|refin|revise|relax|extend",
    "cleaning":r"插值|清理|清洗|缺失|异常值|量纲化|平滑|cleaning|missing|outlier|standardiz|interpolat",
    "validation":r"验证|检验|误差|灵敏|收敛|对照|交叉|稳健|偏差|error|converg|validat|test(?:ing)?|sensitiv|robust",
    "uncertainty":r"不确定|置信|区间|上界|变异|uncertain|interval|bootstrap|variability",
    "limit":r"但|局限|限制|不足|假设|忽略|仅适用|假定|limitation|assum|however|caveat|restrict|only valid",
}
_COMPILED={k:re.compile(v,re.I) for k,v in _FUNCTIONS.items()}


def _language(rows):
    text=" ".join(r.text for r in rows if not r.mono)
    cn=len(re.findall(r"[\u4e00-\u9fff]",text))
    en=len(re.findall("[a-zA-Z]",text))
    lang="zh" if cn>=.3*en and cn>0 else ("en" if en else "uncertain")
    sentences=re.split(r"[。！？!?]+|(?<!\d)\.(?=\s|$)|(?<=\d)\.(?=\s+[A-Z])",text)
    lengths=[]
    terms=Counter()
    order=[]
    for line in sentences:
        size=len(re.findall(r"[\u4e00-\u9fff]|[A-Za-z]+(?:'[a-z]+)?|\d+(?:\.\d+)?",line))
        if not 4<=size<=250:
            continue
        lengths.append(size)
        labels=[]
        for role,pattern in _COMPILED.items():
            if m:=pattern.search(line):
                terms[role]+=1
                labels.append((m.start(),role))
        for _,role in sorted(labels):
            if not order or role!=order[-1]:
                order.append(role)
    pairs=Counter(zip(order,order[1:]))
    hints={k:terms[k] for k in ("cleaning","comparison","validation","uncertainty","limit")}
    return (dict(primary=lang,prose_units=len(lengths),median_length=median(lengths) if lengths else None,
                 length_unit="CJK characters plus words and numbers",discourse=dict(terms),
                 common_transitions=[dict(first=k[0],then=k[1],count=c) for k,c in pairs.most_common(6)],
                 acronym_definitions=len(re.findall(r"\(\s*[A-Z]{2,8}\s*\)",text))),
            dict(cues=hints,caution="语言线索不能证明完成了任何实验或验证。"))


def _rhythm(rows,outline,sizes):
    weights=Counter()
    steps=[]
    h=0
    for row in rows:
        while h<len(outline) and (outline[h]["page"],outline[h].get("y",0)) <= (row.page,row.y+.15):
            role=outline[h]["role"]
            if role!="other" and (not steps or steps[-1]!=role):
                steps.append(role)
            h+=1
        key=outline[h-1]["role"] if h else "front"
        weights[key]+=len(row.text)
    length=max(1,sum(weights.values()))
    return (dict(heading_counts=dict(Counter(str(h["level"]) for h in outline)),
                 body_share={k:round(n/length,4) for k,n in weights.items()},body_sequence=steps),
            dict(task_headings=sum(bool(m.get("task")) for m in outline),
                 transitions=[dict(first=k[0],then=k[1],count=c) for k,c in Counter(zip(steps,steps[1:])).most_common(8)]))


def _geometry(rows,sizes,body,outline,three_rules):
    pages=defaultdict(list)
    for r in rows:
        if not r.mono and len(r.text)>=12 and body*.9<=r.size<=body*1.1:
            pages[r.page].append(r)
    margins=[]
    for p,items in pages.items():
        if len(items)<3:
            continue
        w,h=sizes[p]
        margins.append((min(v.x for v in items)/w,1-max(v.right for v in items)/w,
                        min(v.y for v in items)/h,1-max(v.bottom for v in items)/h))
    return dict(body_pt=body,heading_pt=sorted({h["points"] for h in outline if "points" in h},reverse=True),
                median_prose_margins={k:round(median(x),3) for k,x in zip(("left","right","top","bottom"),zip(*margins))},
                three_rule_candidates=three_rules,pages_with_prose=len(pages))


def analyse(data,role,*,check_pages=(),marks=()):
    """Full reading of page layout with a minimal, redacted output contract."""
    import pymupdf
    with pymupdf.open(stream=data,filetype="pdf") as doc:
        if doc.needs_pass or len(doc)==0:
            raise ValueError("encrypted or empty")
        rows,sizes,scan=_read(doc)
        body=_body(rows)
        index=_index_pages(rows)
        visible=_layout_outline(rows,sizes,body,role,index)
        outline,method,invalid=_reconcile(doc,visible,role)
        _attach(outline,marks,sizes)
        zones=_zone_pages(sizes,index,visible,outline)
        core={p for p,z in zones.items() if z=="body"}
        # Preserve body paragraphs on the first page of back matter.
        cut={}
        for item in visible:
            page=item["page"]
            if (zones[page] in ("appendix","references","disclosure") and zones.get(page-1)=="body"
                    and item["role"] in ("appendix","references","disclosure")):
                cut[page]=min(cut.get(page,math.inf),item["y"])
        mixed={p:y for p,y in cut.items() if any(r.page==p and r.bottom<y-.5 and
               len(r.text)>10 and r.size>=.9*body and not r.mono for r in rows)}
        active=[r for r in rows if r.page in core or (r.page in mixed and r.bottom<mixed[r.page])]
        for p in mixed:
            zones[p]="mixed"
        core.update(mixed)
        prose=[r for r in active if len(r.text)>6 and r.size>=body*.9 and not r.mono]
        caps=_caps(active,sizes,body)
        exhibits=_exhibits(doc,active,sizes,caps,max(1,len(core)))
        mathematics=_math_blocks(active,sizes,caps,body,max(1,len(core)))
        language,experiments=_language(prose)
        structure,progression=_rhythm(prose,outline,sizes)
        progression.update({key:language["discourse"].get(key,0) for key in ["transfer","revision"]})
        structure.update(pages=len(doc),mixed_end_y=[dict(page=p,y=y) for p,y in mixed.items()],zones=dict(Counter(zones.values())),analysis_pages=sorted(core))
        layout=_geometry(active,sizes,body,outline,exhibits.pop("three_rule_candidates"))
        if any(type(p) is not int or p not in sizes for p in check_pages):
            raise ValueError("页码超出范围。")
        sparse=[_page_raster(doc[p-1]) for p in sorted(set(scan)|set(check_pages)|{m["page"] for m in marks})]
        for row in sparse:
            row["zone"]=zones[row["page"]]
            row["requested"]=row["page"] in check_pages
            row["reviewed_forms"]=[m["form"] for m in marks if m["page"]==row["page"]]
        return dict(dimensions=dict(structure=structure,exhibits=exhibits,mathematics=mathematics,
                    language=language,progression=progression,layout=layout,experiments=experiments),
                    method=method,outline=outline,invalid_bookmarks=invalid,visual_annotations=marks or [],
                    complementary=[dict(page=r["page"],role=r["role"],level=r["level"]) for r in visible
                        if r["role"] in ("disclosure","abstract","references","memo","appendix")
                        and not any((r["role"],r["page"])==(h["role"],h["page"]) for h in outline)],
                    visual_checks=sparse,limits="仅测结构。正文与附录按物理页近似分区，跨区页、未编号公式、多面板和图像文字请看原页。未复制任一句原文。")


# Input format for visual assistance. A local viewer may report an image-only
# chapter or a figure layout; there is no field for extracted text or commands.
VISUAL_ROLES=("abstract","problem","assumptions","notation","data","model","results","validation",
              "evaluation","conclusion","references","appendix","disclosure","memo","other")
VISUAL_FORMS=("single","panels","decision","code","divider","scan","equation","table","unknown")


def annotations(item):
    if not isinstance(item,dict) or set(item)!={"sha256","observations"}:
        raise ValueError("看图补充仅支持 sha256 和 observations。")
    digest=item["sha256"]
    marks=item["observations"]
    if (not isinstance(digest,str) or not re.fullmatch("[0-9a-f]{64}",digest) or
            not isinstance(marks,list) or not 1<=len(marks)<=1600):
        raise ValueError("提供本地 PDF 指纹和逐页看图记录。")
    seen=set()
    for m in marks:
        if not isinstance(m,dict) or set(m)!={"page","role","level","form","position"}:
            raise ValueError("仅能填写 page、role、level、form、position。")
        if (m["role"] not in VISUAL_ROLES or m["form"] not in VISUAL_FORMS
                or type(m["page"]) is not int or not 1<=m["page"]<=100000
                or type(m["position"]) is not int or not 0<=m["position"]<=999
                or type(m["level"]) is not int or not 0<=m["level"]<=6):
            raise ValueError("页码须为正整数。位置是距页顶的千分比，非标题页 level=0。")
        key=m["page"],m["position"]
        if key in seen:
            raise ValueError("同位置有重复标记。")
        seen.add(key)
    return marks


def _attach(outline,marks,sizes):
    for m in marks:
        p=m["page"]
        if p not in sizes:
            raise ValueError("看图标注超出原稿范围。")
        if not m["level"]:
            continue
        y=round(m["position"]*sizes[p][1]/1000,1)
        existing=next((h for h in outline if h["page"]==p and
                       (("y" in h and abs(y-h["y"])<9) or
                       ("y" not in h and m["level"]==h["level"] and m["role"]==h["role"]))),None)
        if existing:
            if (existing["role"],existing["level"])!=(m["role"],m["level"]):
                raise ValueError("页面标注与既有标题位置冲突，请先复核。")
            existing.update(y=y,visual_support=True)
        else:
            outline.append(dict(page=p,y=y,role=m["role"],level=m["level"],evidence="visual_annotation"))
    if marks:
        outline.sort(key=lambda h:(h["page"],h.get("y",0)))
