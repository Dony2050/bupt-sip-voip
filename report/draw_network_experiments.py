"""Draw the three tested paths and the paired SIP timelines from the field log."""
from functools import lru_cache
from pathlib import Path
import json
import os
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1] / "docs"
DEST = ROOT / "diagrams"
INK, SECONDARY, RULE = "#162D43", "#3E5267", "#CDDAE4"
SIP, RTP = "#184F97", "#006A61"
SCALE = 3

@lru_cache(None)
def font(size, bold):
    style = 'Medium' if bold else 'Light'
    default = f'/System/Library/Fonts/STHeiti {style}.ttc'
    path = os.environ.get('BUPT_CN_FONT', default)
    return ImageFont.truetype(path, size*SCALE, index=int(path == default))

def xy(*args):
    return tuple(round(a*SCALE) for a in args)

def text(x,y,label,size=24,color=INK,bold=False,left=False):
    ft=font(size,bold)
    a,b,c,d=ft.getbbox(label)
    x,y=xy(x,y)
    painter.text((x-a if left else x-(a+c)/2,y-(b+d)/2),label,font=ft,fill=color)

def line(x1,y1,x2,y2,color=RULE,width=1):
    painter.line(xy(x1,y1,x2,y2),fill=color,width=round(SCALE*width))

def arrow(x1,x2,y,color,duplex=False):
    sign=1 if x2>x1 else -1
    if color==RTP:
        for x in range(int(min(x1,x2)),int(max(x1,x2))-6,18):
            line(x,y,x+11,y,color,3.5)
    else:
        line(x1,y,x2,y,color,3)
    def head(x,d):
        painter.polygon([xy(x,y),xy(x-14*d,y-7),xy(x-14*d,y+7)],fill=color)
    head(x2,sign)
    if duplex: head(x1,-sign)

def box(x1,y1,x2,y2,fill):
    painter.rounded_rectangle(xy(x1,y1,x2,y2),radius=9*SCALE,fill=fill)

def start(w,h):
    global image,painter
    image=Image.new('RGB',xy(w,h),'white')
    painter=ImageDraw.Draw(image)

def save(name):
    DEST.mkdir(exist_ok=True)
    image.save(DEST/name,dpi=(420,420))

def paths():
    start(1200,592)
    text(8,29,'接入方式',26,INK,True,True)
    arrow(378,462,29,SIP,True)
    text(482,29,'SIP 信令',24,SIP,True,True)
    arrow(727,811,29,RTP,True)
    text(831,29,'音视频媒体',24,RTP,True,True)
    for i,(title,sub,service) in enumerate([
        ('校内局域网','两台 Mac','校内 SIP 代理'),
        ('P2P 直连','跨系统互拨',''),
        ('VPS 穿透','两台 Mac','VPS 上的 SIP 代理')]):
        y=140+178*i
        line(6,y-84,1194,y-84,SECONDARY if not i else RULE,1.6)
        text(6,y-18,title,28,INK,True,True)
        text(6,y+23,sub,22,SECONDARY,False,True)
        for cx,device,number in [(307,'Mac A','3001'),(1090,'Windows 虚拟机' if i==1 else 'Mac B','3004')]:
            box(cx-93,y-59,cx+93,y+59,'#EEF2F6')
            text(cx,y-18,device,21 if i==1 and cx>500 else 26,INK,True)
            text(cx,y+21,number,23,SECONDARY)
        if service:
            box(550,y-64,846,y-6,'#E8F0FB')
            text(698,y-35,service,24,SIP,True)
            arrow(411,541,y-35,SIP,True)
            arrow(855,985,y-35,SIP,True)
        else:
            arrow(411,985,y-24,SIP,True)
            text(698,y-49,'按对端 SIP 地址拨号',22,SIP)
        if i<2:
            arrow(411,985,y+52,RTP,True)
            text(698,y+25,'端到端直接传输',22,RTP)
        else:
            box(550,y+6,846,y+64,'#E2F3F0')
            text(698,y+35,'VPS 上的 TURN 中继',23,RTP,True)
            arrow(411,541,y+35,RTP,True)
            arrow(855,985,y+35,RTP,True)
            for x,n in [(476,'TCP'),(920,'UDP')]:
                text(x,y,n,22,SECONDARY,True)
    line(6,587,1194,587,SECONDARY,1.6)
    save('07_dual_mac_paths.png')

def timeline():
    data=json.loads((ROOT/'双机通话实验.json').read_text(encoding='utf-8'))
    start(1200,652)
    line(600,4,600,641,RULE,2)
    for off,first,finish,rev in [(0,'17:25:01','17:25:25',True),(612,'17:25:52','17:26:13',False)]:
        seconds=next(c['seconds'] for c in data['clientHistory'] if c['end']==finish)
        events=[s for s in data['kamailio'] if first<=s[:8]<=finish]
        x1,x2=off+174,off+535
        text(off+10,30,('B 拨 A' if rev else 'A 回拨 B'),30,INK,True,True)
        text(off+482,30,f'通话 {seconds} 秒',24,RTP,True)
        line(off+7,61,off+581,61,SECONDARY,1.5)
        text(off+14,100,'北京时间',20,SECONDARY,False,True)
        text(x1,100,'A  3001',23,SIP,True)
        text(x2,100,'B  3004',23,SIP,True)
        text((x1+x2)/2,100,'VPS',23,SECONDARY,True)
        for x in [x1,x2]: line(x,128,x,620,SECONDARY,1.5)
        lines=[('forward INVITE','INVITE',rev), ('reply INVITE 180','180 响铃',not rev),
               ('reply INVITE 200','200 接听',not rev),('forward BYE','BYE 挂断',not rev),
               ('reply BYE 200','200 确认',rev)]
        for (kind,label,reverse),y in zip(lines,[188,269,350,503,589]):
            row=next(s for s in events if kind in s)
            assert row.endswith('udp' if reverse else 'tcp')
            text(off+10,y-11,row[:8],23,SECONDARY,False,True)
            text((x1+x2)/2,y-26,label,24,SIP,True)
            a,b=(x2,x1) if reverse else (x1,x2)
            arrow(a,b,y,SIP)
            center=(a+b)/2
            painter.ellipse(xy(center-6,y-6,center+6,y+6),fill=SIP)
        box(x1+4,378,x2-4,434,'#E2F3F0')
        text((x1+x2)/2,406,'音视频通话',24,RTP,True)
    save('08_vps_sequence.png')

if __name__=='__main__':
    paths()
    timeline()
