#!/usr/bin/env python3
"""Independent original-image translation registration fixtures."""
from pathlib import Path
import hashlib
import json
import math
import random

import numpy as np
from PIL import Image,ImageDraw,ImageFont

HERE=Path(__file__).resolve().parent
FONT=Path('/System/Library/Fonts/Supplemental')
PAD=80


def texture(w,h,seed,palette):
    rng=np.random.default_rng(seed);a=np.zeros((h,w),np.float32)
    for grid,gain in [(8,.48),(27,.22),(83,.12),(151,.06)]:
        n=Image.fromarray(np.uint8(rng.integers(0,256,(max(3,round(grid*h/w)),grid))))
        a+=(np.asarray(n.resize((w,h),Image.Resampling.BICUBIC),dtype=np.float32)/255-.5)*gain
    a+=rng.normal(0,.018,(h,w))+.5
    rgb=np.array(palette[0])+(np.array(palette[1])-palette[0])*a[:,:,None]
    return Image.fromarray(np.uint8(rgb.clip(0,255)))


class Board:
    def __init__(self,w,h,bg):
        self.w,self.h=w,h;self.bg=bg;self.im=Image.new('RGBA',(w*2,h*2));self.d=ImageDraw.Draw(self.im)
    def p(self,xy):return round(xy[0]*self.w*2),round(xy[1]*self.h*2)
    def b(self,box):return *self.p(box[:2]),*self.p(box[2:])
    def line(self,pts,col,stroke=2):self.d.line([self.p(p) for p in pts],fill=col,width=max(1,round(stroke*self.w/650*2)),joint='curve')
    def box(self,b,col,r=0,outline=None,stroke=1):
        if r:self.d.rounded_rectangle(self.b(b),radius=round(r*self.w*2),fill=col,outline=outline,width=max(1,round(stroke*self.w/650*2)))
        else:self.d.rectangle(self.b(b),fill=col,outline=outline,width=max(1,round(stroke*self.w/650*2)))
    def ellipse(self,b,col,outline=None,stroke=1):self.d.ellipse(self.b(b),fill=col,outline=outline,width=max(1,round(stroke*self.w/650*2)))
    def text(self,p,t,size,color,bold=False,serif=False):
        name=('Georgia Bold.ttf' if bold else 'Georgia.ttf') if serif else ('Arial Bold.ttf' if bold else 'Arial.ttf')
        f=ImageFont.truetype(str(FONT/name),max(10,round(size*self.w/650*2)));self.d.text(self.p(p),t,font=f,fill=color)
    def finish(self):return Image.alpha_composite(self.bg.convert('RGBA'),self.im.resize((self.w,self.h),Image.Resampling.LANCZOS)).convert('RGB')


def scene(w,h,family,seed):
    rng=random.Random(seed);palettes=[((229,216,185),(253,246,225)),((86,118,124),(184,202,183)),((194,146,99),(239,221,167)),((221,229,226),(251,251,242)),((200,215,226),(252,247,233)),((91,64,43),(208,176,132)),((46,78,87),(154,192,185)),((222,213,238),(249,244,237)),((29,37,59),(101,111,135)),((203,206,188),(249,247,230)),((218,201,158),(247,231,191)),((93,106,82),(196,192,137))]
    c=Board(w,h,texture(w,h,seed,palettes[family]));dec=['#724e47','#315c61','#784b35','#3c5a57','#475b78','#544134','#bcd9ca','#6a577d','#c8d0ee','#647260','#785e31','#e5dbb4'][family]
    if family==0:
        c.text((.13,.14),'FABLE / KITCHEN',13,dec,True);c.text((.13,.21),'Evening menu',35,dec,True,True)
        for k,name in enumerate(['House olives','Braised lentils','Carrot and farro','Rosemary duck','Pear tart']):
            y=.34+k*.093;c.text((.13,y),name,19,dec,False,True);c.text((.72,y),str(7+(k+1)*3),15,dec,True);c.line([(.13,y+.055),(.78,y+.055)],'#b6a387',1)
    elif family==1:
        for k in range(32):
            x=rng.uniform(.09,.92);y=rng.uniform(.09,.92);r=rng.uniform(.008,.045);c.ellipse((x-r,y-r,x+r,y+r*1.35),None,dec,rng.choice([1,2,4]))
        for k in range(13):
            y=.16+k*.052;pts=[(.12+j*.027,y+.045*math.sin(j*.72+k*.2)+.014*math.cos(j*2.7)) for j in range(28)];c.line(pts,'#e1d4a9',1.8)
    elif family==2:
        c.box((.13,.11,.86,.89),'#f4e3bf',.015)
        c.text((.18,.16),'Made for mornings',32,dec,True,True);c.text((.18,.25),'THE BAKERY FIELD GUIDE',12,dec,True)
        for k in range(6):
            x=.18+k%3*.22;y=.36+k//3*.22;c.ellipse((x,y,x+.17,y+.149),rng.choice(['#c28a4c','#a4653a','#d2a062']));c.line([(x+.045,y+.043),(x+.11,y+.08)],'#f3dbb3',3)
    elif family==3:
        c.box((.12,.13,.86,.86),'#f9faf3',.01,dec,2)
        for i in range(6):
            x=.15+i*.104;c.line([(x,.18),(x,.82)],'#b3bfb6',2)
        for j in range(5):
            y=.2+j*.125;c.line([(.15,y),(.83,y)],'#b3bfb6',1)
        for k in range(21):
            x=.17+rng.randrange(6)*.103;y=.22+rng.randrange(5)*.123;c.box((x,y,x+.065,y+.07),rng.choice(['#94b1a0','#d3c4a4','#82a1a0']),.004)
        c.text((.15,.095),'SUPPLY / BAY 06',16,dec,True)
    elif family==4:
        c.text((.11,.12),'TEMPERATURE SERIES',17,dec,True);c.text((.11,.19),'Hourly chart  /  Station 11',28,dec,True,True)
        for k in range(6):c.line([(.18,.31+k*.091),(.86,.31+k*.091)],'#aab8bf',1)
        for k in range(9):c.line([(.18+k*.085,.31),(.18+k*.085,.765)],'#b9c3c4',1)
        for j,col in enumerate(['#a96260','#4a748d','#6d9677']):
            pts=[(.18+i*.0149,.46+.093*math.sin(i*.22+j*.92)+.062*j+.012*math.sin(i*.93)) for i in range(45)];c.line(pts,col,3)
        for k in range(8):c.text((.18+k*.085,.78),f'{k*3:02}',11,dec)
    elif family==5:
        for row in range(3):
            y=.105+row*.27;c.box((.1,y+.22,.9,y+.243),'#70523b',.004);x=.115
            while x<.85:
                width=rng.uniform(.024,.068);height=rng.uniform(.13,.21);col=rng.choice(['#ead6a4','#8d9f7a','#b37e5e','#9baab3','#d5ae70','#b39199']);c.box((x,y+.22-height,x+width,y+.219),col,.003)
                if rng.randrange(3):c.line([(x+.008,y+.207-height),(x+width-.008,y+.207-height)],'#f6e5c4',1.1)
                x+=width+.008
    elif family==6:
        for k in range(17):
            y=rng.uniform(.1,.9);x=rng.uniform(.1,.9)
            c.line([(x-.04,y+.05),(x-.02,y+.015),(x,y),(x+.02,y-.027),(x+.05,y-.06)],rng.choice(['#4d7775','#c1d9bf','#89b4a1']),rng.choice([1,2,4]))
            c.ellipse((x-.017,y-.025,x+.013,y+.04),None,'#91bda4',1)
        for k in range(30):
            x=rng.uniform(.1,.89);y=rng.uniform(.1,.9);r=rng.uniform(.002,.006);c.ellipse((x-r,y-r,x+r,y+r*1.5),'#d0e0c3')
    elif family==7:
        c.text((.09,.1),'Grand hall / evening seating',25,dec,True);c.ellipse((.33,.18,.67,.34),'#b6a8c7');c.text((.453,.23),'STAGE',14,dec,True)
        for row in range(6):
            for k in range(11):
                x=.15+k*.066+(row%2)*.018;y=.41+row*.073;col=rng.choice(['#b2a1c9','#adbecb','#d5b9ba']);c.box((x,y,x+.047,y+.047),col,.006)
            c.text((.1,.414+row*.073),str(row+1),12,dec,True)
    elif family==8:
        c.text((.1,.12),'ECLIPSE / 04',18,dec,True);c.text((.1,.18),'Beyond noon',34,dec,False,True)
        for n in range(8):
            a=n*math.tau/8;r=.038+n*.003;x=.5+.24*math.cos(a);y=.53+.25*math.sin(a);c.ellipse((x-r,y-r,x+r,y+r),'#c4b38e');c.ellipse((x-r*.45,y-r,x+r*1.2,y+r),'#35425e')
        for n in range(4):c.ellipse((.50-.1*n,.53-.09*n,.50+.1*n,.53+.09*n),None,'#8495bd',1)
    elif family==9:
        c.text((.1,.1),'Network / cross-section',25,dec,True);nodes=[]
        for k in range(24):nodes.append((rng.uniform(.14,.86),rng.uniform(.23,.82)))
        for k,p in enumerate(nodes):
            for j in [(k+1)%24,(k+5)%24]:c.line([p,nodes[j]],'#a1a995',1)
            x,y=p;c.ellipse((x-.014,y-.02,x+.014,y+.02),rng.choice(['#789989','#c0a679','#a2ad8f']),dec,1)
    elif family==10:
        c.text((.09,.1),'Postal ledger  /  hand set',27,dec,True,True)
        for k in range(6):
            x=.11+k%2*.40;y=.24+k//2*.20;c.box((x,y,x+.35,y+.16),'#e6d3a2',.003,dec,1)
            c.text((x+.015,y+.015),f'INLAND / {rng.randrange(100,999)}',11,dec,True);c.text((x+.015,y+.058),rng.choice(['Marlowe','Tavistone','Old ferry','Clearpoint']),18,dec,False,True)
            c.ellipse((x+.25,y+.043,x+.315,y+.122),None,'#a38551',2)
    else:
        for k in range(23):
            x=rng.uniform(.08,.92);y=rng.uniform(.63,.9);tipx=x+rng.uniform(-.12,.12);tipy=y-rng.uniform(.13,.62)
            c.line([(x,y),(x+.005,(y+tipy)/2),(tipx,tipy)],rng.choice(['#4d664c','#809565','#b5b67e']),rng.randrange(1,5));c.ellipse((tipx-.009,tipy-.025,tipx+.01,tipy+.027),'#9e9859')
        c.text((.1,.1),'REEDBED / 13:06',15,dec,True);c.text((.1,.16),'Wind study',32,dec,False,True)
    return c.finish()


def translated_crop(full,w,h,dx,dy):
    return full.crop((PAD+dx,PAD+dy,PAD+dx+w,PAD+dy+h))


def photometric(im,index):
    p=np.asarray(im).astype(np.float32)
    mods=[(1.11,[8,-7,4]),(.83,[14,5,-10]),(1.04,[-16,9,17]),(.9,[13,12,12])];gain,delta=mods[index%4]
    return Image.fromarray(np.uint8(np.clip((p-128)*gain+128+np.array(delta),0,255)))


def blur_change(im):
    from PIL import ImageFilter
    return im.filter(ImageFilter.GaussianBlur(radius=.8))


def occlude(im,index):
    out=im.copy();w,h=out.size;x=(index*71+29)%max(1,w//2);y=(index*43+37)%max(1,h//2);d=ImageDraw.Draw(out);d.rectangle((x,y,min(w-1,x+w//4),min(h-1,y+h//4)),fill=['#ded2bd','#223141','#79847b'][index%3]);return out


def patterned(w,h,category,seed):
    if category=='uniform':return Image.new('RGB',(w,h),(173,179,187))
    rng=np.random.default_rng(seed)
    if category=='near_uniform':
        noise=rng.integers(-1,2,size=(h,w,1));return Image.fromarray(np.uint8(np.clip(np.array([173,179,187])+noise,0,255)))
    x,y=np.meshgrid(np.arange(w),np.arange(h));period=16 if category=='periodic16' else 12
    phase=((x%period<period//2)^(y%period<period//2));rgb=np.where(phase[:,:,None],np.array([90,122,128]),np.array([186,203,199]));return Image.fromarray(np.uint8(rgb))


def build_case(split,family,index,category,rng):
    w,h=rng.choice([(312,238),(430,280),(480,335),(620,420),(720,473)])
    seed=rng.randrange(2**32);mask=None;expected='SUCCESS';dx,dy=rng.choice([(-9,7),(14,-11),(-19,-13),(8,17),(25,-23),(-31,5),(5,30)])
    if category in ['uniform','near_uniform','periodic16','periodic12']:
        full=patterned(w+2*PAD,h+2*PAD,category,seed);expected='AMBIGUOUS';dx,dy=rng.choice([(4,8),(12,-4),(-16,0),(7,7)]);reason='The visible scene offers no uniquely recoverable translation under multiple offsets or negligible structure.'
    else:
        full=scene(w+2*PAD,h+2*PAD,family,seed);reason='The candidate is a crop of the same original scene at a known translation.'
    if category=='zero':dx,dy=0,0
    elif category=='near_limit':dx,dy=rng.choice([(31,1),(-32,0),(0,32),(23,-22)])
    elif category=='max_shift_exceeded':dx,dy=rng.choice([(43,5),(-47,12),(0,51),(-36,-41)]);expected='FAILURE';reason='The unique generating translation exceeds the explicit ±32-pixel search limit on at least one axis.'
    target=translated_crop(full,w,h,0,0);candidate=translated_crop(full,w,h,dx,dy)
    if category in ['exposure','rgb_and_antialias','occlusion_mask']:
        candidate=photometric(candidate,index);reason+=' Exposure, RGB tone, or contrast also changes.'
    if category=='rgb_and_antialias':candidate=blur_change(candidate);reason+=' Fine rendered edges have slightly different antialiasing.'
    if category in ['occlusion','occlusion_mask']:
        candidate=occlude(candidate,index);reason+=' A localized covering patch does not change the underlying known translation.'
    if category in ['mask','occlusion_mask']:
        mask=Image.new('L',(w,h),0);draw=ImageDraw.Draw(mask)
        if index%2:draw.ellipse((round(w*.15),round(h*.15),round(w*.85),round(h*.88)),fill=255)
        else:
            draw.rectangle((round(w*.08),round(h*.1),round(w*.51),round(h*.55)),fill=255);draw.rectangle((round(w*.57),round(h*.38),round(w*.9),round(h*.86)),fill=255)
        reason+=' Only the designated target-frame mask regions are eligible evidence.'
    if category=='near_uniform':candidate=Image.new('RGB',(w,h),(173,179,187));reason+=' The tiny incidental variations are absent in the other capture.'
    if category in ['rotation','scale']:
        expected='FAILURE';dx,dy=None,None
        if category=='rotation':candidate=target.rotate(11,Image.Resampling.BICUBIC,fillcolor=(117,131,129));reason='An intentional 11-degree rotation is out of the translation-only model; there is no unique exact translating offset.'
        else:
            scaled=target.resize((round(w*1.19),round(h*1.19)),Image.Resampling.LANCZOS);x=(scaled.width-w)//2;y=(scaled.height-h)//2;candidate=scaled.crop((x,y,x+w,y+h));reason='A 19% scaling about the frame center is out of the translation-only model; there is no global exact translating offset.'
    if category=='zero':reason='Target and candidate are identical, with zero translation.'
    return target,candidate,mask,expected,dx,dy,reason


def write_split(split,families,seed):
    rng=random.Random(seed);records=[];root=HERE/'fixtures'/split;root.mkdir(parents=True,exist_ok=True)
    for i,family in enumerate(families):
        if split=='dev':categories=['zero' if i==0 else 'translation','near_limit' if i%2 else 'rgb_and_antialias',['periodic16','max_shift_exceeded','mask','rotation'][i]]
        else:categories=['translation',['zero','near_limit','exposure','rgb_and_antialias'][i%4],['mask','occlusion','occlusion_mask','near_limit'][i%4],['uniform','near_uniform','periodic12','max_shift_exceeded','periodic16','scale','rotation','max_shift_exceeded'][i]]
        rng.shuffle(categories)
        for j,category in enumerate(categories):
            target,candidate,mask,expected,dx,dy,reason=build_case(split,family,i*9+j,category,rng)
            assert target.size==candidate.size
            if expected=='SUCCESS':assert dx is not None and max(abs(dx),abs(dy))<=32
            if category=='max_shift_exceeded':assert max(abs(dx),abs(dy))>32
            if mask is not None:assert mask.size==target.size
            id=hashlib.sha256(f'reg-{split}-{rng.getrandbits(128)}'.encode()).hexdigest()[:14];folder=root/id;folder.mkdir(exist_ok=True)
            for name,img in [('target',target),('candidate',candidate),('mask',mask)]:
                if img is not None:img.save(folder/f'{name}.png',compress_level=4)
            prefix=f'fixtures/{split}/{id}/';rec={'id':id,'target':prefix+'target.png','candidate':prefix+'candidate.png','width':target.width,'height':target.height,'expected':expected,'dx':dx,'dy':dy,'category':category,'reason':reason}
            if expected=='AMBIGUOUS':rec['dx_dy_unique']=False
            if mask is not None:rec['mask']=prefix+'mask.png'
            records.append(rec)
    rng.shuffle(records);manifest={'schema_version':1,'split':split,'max_shift':32,'paths_relative_to':'.','coordinate_convention':'dx,dy move candidate pixels into target coordinates; positive dx is right and positive dy is down','expected_labels':{'SUCCESS':'known unique translating offset within max_shift','AMBIGUOUS':'no trustworthy unique translation','FAILURE':'known translation outside max_shift or out-of-model nontranslation'},'mask_convention':'white = comparison included; black = comparison excluded; target coordinates','cases':records};(HERE/f'{split}_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(split,len(records),{label:sum(r['expected']==label for r in records) for label in ['SUCCESS','AMBIGUOUS','FAILURE']})


if __name__=='__main__':
    write_split('dev',range(4),847240)
    write_split('holdout',range(4,12),179215)
