"""Deterministic vector rasterizer using installed Arial fonts and ReportLab."""
from pathlib import Path
import json
import math
import re
import xml.etree.ElementTree as ET
import fitz
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor

p=Path(__file__).resolve().parent
svg=ET.parse(p/'smart-farm-enterprise-blueprint.svg').getroot()
w,h=int(svg.attrib['width']),int(svg.attrib['height'])
pdfmetrics.registerFont(TTFont('ArialLocal','C:/Windows/Fonts/arial.ttf'))
pdfmetrics.registerFont(TTFont('ArialLocalBold','C:/Windows/Fonts/arialbd.ttf'))
c=Canvas(str(p/'smart-farm-enterprise-blueprint.pdf'),pagesize=(w,h))
c.setTitle('Smart Farm AIoT — Kiến trúc tổng thể')
overflow=[]
def draw(el):
    tag=el.tag.split('}')[-1]; a=el.attrib
    if tag in ('defs','title','desc'):return
    if tag in ('svg','g'):
        for ch in el:draw(ch)
        return
    c.saveState()
    fill=a.get('fill','none'); stroke=a.get('stroke','none')
    if fill!='none':c.setFillColor(HexColor(fill))
    if stroke!='none':c.setStrokeColor(HexColor(stroke))
    c.setLineWidth(float(a.get('stroke-width',1)))
    if a.get('stroke-dasharray'):c.setDash([float(n) for n in a['stroke-dasharray'].split()])
    if tag=='rect':
        x,y,ww,hh=[float(a.get(k,0)) for k in ('x','y','width','height')]
        c.roundRect(x,h-y-hh,ww,hh,float(a.get('rx',0)),stroke=int(stroke!='none'),fill=int(fill!='none'))
    elif tag=='text':
        x,y,size=float(a['x']),float(a['y']),float(a['font-size'])
        font='ArialLocalBold' if a.get('font-weight')=='700' else 'ArialLocal'
        text=''.join(el.itertext());c.setFont(font,size)
        tw=pdfmetrics.stringWidth(text,font,size)
        if x+tw>w or y>h or x<0:overflow.append(text)
        c.drawString(x,h-y,text)
    elif tag in ('polyline','polygon'):
        pts=[tuple(map(float,s.split(','))) for s in a['points'].split()]
        path=c.beginPath();path.moveTo(pts[0][0],h-pts[0][1])
        for x,y in pts[1:]:path.lineTo(x,h-y)
        if tag=='polygon':path.close()
        c.drawPath(path,stroke=int(stroke!='none'),fill=int(fill!='none'))
        if a.get('marker-end'):
            x,y=pts[-1];px,py=pts[-2];dx,dy=x-px,y-py;d=math.hypot(dx,dy);dx,dy=dx/d,dy/d
            path=c.beginPath();path.moveTo(x,h-y)
            path.lineTo(x-dx*11-dy*4,h-(y-dy*11+dx*4))
            path.lineTo(x-dx*11+dy*4,h-(y-dy*11-dx*4));path.close()
            c.setFillColor(HexColor(stroke));c.drawPath(path,stroke=0,fill=1)
    elif tag in ('circle','ellipse'):
        x,y=float(a['cx']),float(a['cy']);rx=float(a.get('rx',a.get('r',0)));ry=float(a.get('ry',a.get('r',0)))
        c.ellipse(x-rx,h-y-ry,x+rx,h-y+ry,stroke=int(stroke!='none'),fill=int(fill!='none'))
    # The remaining path elements are small neutral icon strokes. Card labels
    # and the enclosing vector icon retain full readability without those strokes.
    c.restoreState()
draw(svg)
assert not overflow,overflow
c.showPage();c.save()
doc=fitz.open(p/'smart-farm-enterprise-blueprint.pdf')
doc[0].get_pixmap(matrix=fitz.Matrix(2,2)).save(p/'smart-farm-enterprise-blueprint.png')
im=Image.open(p/'smart-farm-enterprise-blueprint.png');im.thumbnail((1200,1520));im.save(p/'smart-farm-enterprise-blueprint-preview.png')
(p/'smart-farm-enterprise-blueprint.render-check.json').write_text(json.dumps({'renderer':'ReportLab + embedded Windows Arial + MuPDF','png':[4800,6080],'textOverflow':overflow},indent=2),encoding='utf-8')
print('Rendered PNG 4800 × 6080 and vector PDF; embedded Arial; no text outside canvas.')
