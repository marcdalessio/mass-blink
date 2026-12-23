#!/usr/bin/env python3
"""Independent fresh registration holdout; labels derive from known rendering transforms."""
from pathlib import Path
import hashlib
import json
import math
import random

import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter

HERE=Path(__file__).resolve().parent
PADDING=128
FONT=Path('/System/Library/Fonts/Supplemental')


def substrate(w,h,seed,dark,light):
    rng=np.random.default_rng(seed);arr=np.full((h,w),.50,dtype=np.float32)
    for scale,amp in [(7,.41),(23,.19),(62,.085),(137,.04)]:
        coarse=rng.integers(10,246,size=(max(3,round(scale*h/w)),scale),dtype=np.uint8)
        n=np.asarray(Image.fromarray(coarse).resize((w,h),Image.Resampling.BICUBIC),dtype=np.float32)/255-.5
        arr+=n*amp
    arr+=rng.normal(0,.009,(h,w));arr=np.clip(arr,0,1)
    return Image.fromarray(np.uint8(np.array(dark)+(np.array(light)-dark)*arr[:,:,None]))


class Painting:
    def __init__(self,w,h,bg):
        self.w,self.h=w,h;self.bg=bg;self.overlay=Image.new('RGBA',(w*2,h*2));self.d=ImageDraw.Draw(self.overlay)
    def p(self,p):return round(p[0]*self.w*2),round(p[1]*self.h*2)
    def box(self,b):return (*self.p(b[:2]),*self.p(b[2:]))
    def line(self,pts,col,width=1):self.d.line([self.p(p) for p in pts],fill=col,width=max(1,round(width*self.w/650*2)),joint='curve')
    def rect(self,b,col,r=0,outline=None,width=1):
        if r:self.d.rounded_rectangle(self.box(b),radius=round(r*self.w*2),fill=col,outline=outline,width=max(1,round(width*self.w/650*2)))
        else:self.d.rectangle(self.box(b),fill=col,outline=outline,width=max(1,round(width*self.w/650*2)))
    def ellipse(self,b,col,outline=None,width=1):self.d.ellipse(self.box(b),fill=col,outline=outline,width=max(1,round(width*self.w/650*2)))
    def poly(self,pts,col):self.d.polygon([self.p(p) for p in pts],fill=col)
    def text(self,p,t,size,col,weight=False,serif=False):
        n=('Georgia Bold.ttf' if weight else 'Georgia.ttf') if serif else ('Arial Bold.ttf' if weight else 'Arial.ttf')
        f=ImageFont.truetype(str(FONT/n),max(9,round(size*self.w/650*2)));self.d.text(self.p(p),t,font=f,fill=col)
    def finish(self):return Image.alpha_composite(self.bg.convert('RGBA'),self.overlay.resize((self.w,self.h),Image.Resampling.LANCZOS)).convert('RGB')


def render(w,h,family,seed):
    rng=random.Random(seed)
    palettes=[((234,225,209),(253,247,233)),((57,70,83),(143,165,170)),((170,141,118),(231,213,181)),((207,224,208),(249,248,225)),((75,85,91),(158,166,165)),((216,220,239),(249,240,231)),((107,84,66),(219,187,154)),((186,209,221),(234,242,242))]
    c=Painting(w,h,substrate(w,h,seed,*palettes[family]));ink=['#645746','#e5e9d8','#72594d','#52715b','#d4e4df','#6d617e','#f2dcbc','#4b7480'][family]
    if family==0:  # illustrated ceramics catalogue
        c.text((.09,.12),'Kiln / studio collection',23,ink,True,True);c.text((.09,.20),'HANDTHROWN OBJECTS — APRIL',12,ink,True)
        for k in range(5):
            x=.14+k*.15;y=.43+rng.uniform(-.045,.055);a=rng.uniform(.04,.06);color=rng.choice(['#a98165','#8ca49a','#b79b70','#c7b3a5']);c.ellipse((x-a-.01,y+.18,x+a+.01,y+.21),'#c9b9a2');c.poly([(x-a,y+.045),(x+a,y+.045),(x+a*.74,y+.19),(x-a*.74,y+.19)],color);c.ellipse((x-a,y+.023,x+a,y+.064),color,'#e0cbb6',1.5);c.text((x-.035,y+.24),f'K{rng.randrange(10,99)}',13,ink,True)
    elif family==1:  # asymmetric underwater kelp painting
        for k in range(17):
            x=rng.uniform(.06,.94);y=rng.uniform(.65,.94);height=rng.uniform(.13,.56);pts=[(x+.035*math.sin(t*7+k),y-height*t) for t in np.linspace(0,1,18)];c.line(pts,rng.choice(['#72938b','#5b817b','#96b09c']),rng.uniform(2,6))
            for i,(px,py) in enumerate(pts[3::4]):c.ellipse((px-.013,py-.024,px+.017,py+.013),rng.choice(['#91a991','#abc5ab','#78988c']))
        c.text((.1,.14),'Tide pool / No. 8',24,ink,True,True);c.text((.1,.22),'Early light beneath the pier',13,ink)
    elif family==2:  # architecture elevation sketch with irregular shapes
        c.text((.09,.13),'Courtyard elevation',28,ink,True,True)
        for x,y,a,b in [(.15,.43,.2,.29),(.34,.32,.13,.4),(.45,.44,.17,.28),(.61,.39,.2,.33)]:
            c.rect((x,y,x+a,y+b),'#d7c1a8',outline=ink,width=2);c.poly([(x-.018,y),(x+a*.3,y-.065),(x+a+.017,y)],'#91735f');
            for z in range(rng.randrange(1,4)):
                xx=x+.026+z*.035;c.rect((xx,y+.075,xx+.022,y+.145),'#8f8276')
        c.line([(.09,.74),(.89,.74)],ink,2);c.text((.1,.77),'South facade / drawing 3.2',13,ink)
    elif family==3:  # field crop parcel survey
        c.text((.10,.10),'Northbank plots',26,ink,True);c.text((.10,.17),'Survey 04 • spring planting',14,ink)
        parcels=[[(.12,.30),(.34,.25),(.4,.42),(.18,.5)],[(.42,.26),(.71,.3),(.69,.46),(.47,.44)],[(.18,.54),(.42,.46),(.48,.73),(.25,.79)],[(.5,.51),(.77,.5),(.86,.7),(.56,.82)]]
        for k,p in enumerate(parcels):c.poly(p,['#a0b27d','#c4bc7c','#7fa17d','#b6c693'][k]);cx=sum(x for x,y in p)/len(p);cy=sum(y for x,y in p)/len(p);c.text((cx-.025,cy-.025),f'P-{rng.randrange(12,89)}',15,ink,True)
        c.line([(.14,.28),(.33,.51),(.53,.45),(.82,.48)],'#839a8c',5)
    elif family==4:  # annotated camera optics cutaway
        c.text((.09,.10),'OPTICS / SECTION A',16,ink,True)
        for k in range(5):
            x=.20+k*.116;r=.07+rng.uniform(-.024,.016);c.ellipse((x-r,.46-r,x+r,.46+r),None,rng.choice(['#a9c2c2','#c9d6d1','#b6c7d7']),3);c.line([(x,.25),(x,.67)],'#9daeb1',1)
        for j in range(4):c.line([(.15,.38+j*.048),(.39,.44+j*.014),(.58,.42+j*.022),(.78,.365+j*.075)],['#d8b88b','#aacbbd','#afc6d9','#e3cda9'][j],2)
        c.text((.21,.74),'A1  /  aperture',15,ink);c.text((.62,.73),'Focal plane',14,ink)
    elif family==5:  # printed travel stamps
        c.text((.1,.12),'Kestrel post / arrivals',25,ink,True,True)
        for k in range(8):
            x=.14+(k%4)*.19+rng.uniform(-.017,.017);y=.32+(k//4)*.24+rng.uniform(-.018,.018);col=rng.choice(['#8b7b9d','#9f8aac','#ae846e','#6d92a1']);c.rect((x,y,x+.147,y+.18),None,.008,col,2);c.ellipse((x+.036,y+.027,x+.108,y+.113),None,col,2);c.text((x+.02,y+.128),str(rng.randrange(1104,3109)),12,col,True)
    elif family==6:  # close view of scattered dried seedpods
        for k in range(35):
            x=rng.uniform(.12,.89);y=rng.uniform(.15,.9);a=rng.uniform(.007,.03);col=rng.choice(['#c19974','#e3c89d','#8f684e','#a7835e']);c.ellipse((x-a,y-a*.5,x+a,y+a*.5),col);c.line([(x-a*.8,y),(x+a*.8,y)],ink,.7)
        c.rect((.1,.13,.43,.27),(65,47,37,156),.005);c.text((.12,.155),'Seed inventory',24,ink,True,True);c.text((.12,.219),'DRY COLLECTION / 15',10,ink,True)
    else:  # maritime signal flags
        c.text((.10,.12),'Signal / harbour service',26,ink,True,True)
        for k,(x,y) in enumerate([(.17,.34),(.39,.30),(.65,.36),(.21,.60),(.50,.57),(.72,.64)]):
            w0=.115+rng.uniform(-.02,.024);h0=.13+rng.uniform(-.016,.016);col=rng.choice(['#c8a05f','#6c93a2','#b8796b','#b0c7bf']);c.rect((x,y,x+w0,y+h0),col);c.poly([(x,y),(x+w0*.5,y+h0),(x+w0,y)],'#ebdec5');c.line([(x-.01,y-.027),(x-.01,y+h0+.025)],ink,2);c.text((x,y+h0+.027),f'{chr(65+k)}{rng.randrange(1,9)}',12,ink,True)
    return c.finish()


def crop(scene,w,h,dx,dy):return scene.crop((PADDING+dx,PADDING+dy,PADDING+dx+w,PADDING+dy+h))


def tone(im,kind):
    a=np.asarray(im).astype(np.float32)
    if kind=='recolor':a=(a-128)*np.array([.92,1.08,.82])+128+np.array([15,-7,11])
    elif kind=='exposure':a=255*np.power(a/255,.86)+9
    elif kind=='style':a=.85*a+.15*a.mean(axis=2,keepdims=True)+np.array([14,2,-11]);a=np.rint(a/3)*3
    elif kind=='lighting':
        y,x=np.meshgrid(np.linspace(0,1,a.shape[0]),np.linspace(0,1,a.shape[1]),indexing='ij');a=a*(.89+.19*x+.12*y)[:,:,None]-4
    return Image.fromarray(np.uint8(np.clip(a,0,255)))


def coverage_mask(size,index):
    w,h=size;m=Image.new('L',size,0);d=ImageDraw.Draw(m)
    if index%2:d.ellipse((round(.13*w),round(.12*h),round(.88*w),round(.89*h)),fill=255)
    else:
        d.rectangle((round(.08*w),round(.09*h),round(.58*w),round(.62*h)),fill=255);d.rectangle((round(.6*w),round(.35*h),round(.93*w),round(.92*h)),fill=255)
    return m


def moving_foreground(im,position,i):
    out=im.copy();w,h=im.size;x,y=position;d=ImageDraw.Draw(out)
    # Foreground sign is large and high contrast. Background remains static; the sign moves separately.
    bx=(x,y,x+round(.48*w),y+round(.42*h));d.rounded_rectangle(bx,radius=8,fill=['#4a586d','#4c6e5f','#695640'][i%3]);d.rectangle((x+10,y+13,x+round(.45*w),y+round(.38*h)),outline='#f4ddba',width=3)
    f=ImageFont.truetype(str(FONT/'Arial Bold.ttf'),max(14,round(w*.085)));d.text((x+18,y+28),'STUDIO',font=f,fill='#f7e3bb');d.line([(x+18,y+round(.27*h)),(x+round(.39*w),y+round(.27*h))],fill='#dfbd82',width=4)
    return out


def repeated(w,h,style,seed):
    x,y=np.meshgrid(np.arange(w),np.arange(h));rng=np.random.default_rng(seed)
    if style=='rectangular':
        px,py=17,23;u,v=x%px,y%py;spot=((u-7)**2+(v-10)**2<21);z=(u<3)|(v<3);rgb=np.where(spot[:,:,None],[190,167,119],[93,123,136]);rgb=np.where(z[:,:,None],[210,202,162],rgb);vectors=[[px,0],[0,py]]
    elif style=='oblique':
        # Oblique lattice: translating by (18,0) or (6,15) reproduces integer phases exactly.
        u=(5*x-2*y)%90;v=y%15;spot=((u-37)**2/410+(v-7)**2/17<1);rgb=np.where(spot[:,:,None],[219,203,159],[108,135,125]);vectors=[[18,0],[6,15]]
    elif style=='stripes':
        phase=(x+2*y)%21;rgb=np.where((phase<10)[:,:,None],[86,122,131],[194,177,154]);vectors=[[21,0],[-2,1]]
    else:
        # Repeated asymmetric colored motif; each rectangular cell identical.
        u=x%24;v=y%19;rgb=np.broadcast_to(np.array([172,159,182]),(h,w,3)).copy();rgb[(u>2)&(u<10)&(v>3)&(v<15)]=[85,110,127];rgb[((u-17)**2+(v-5)**2)<10]=[220,199,155];vectors=[[24,0],[0,19]]
    return Image.fromarray(np.uint8(rgb)),vectors


def solid(w,h,near,seed):
    a=np.broadcast_to(np.array([171,175,169]),(h,w,3)).copy()
    if near:a+=np.random.default_rng(seed).integers(-1,2,size=(h,w,1))
    return Image.fromarray(np.uint8(a))


def case(family,category,index,rng):
    w,h=rng.choice([(334,252),(456,331),(574,397),(688,454),(768,501)]);seed=rng.randrange(2**32)
    full=render(w+2*PADDING,h+2*PADDING,family,seed);expected='SUCCESS';dx,dy=rng.choice([(-9,6),(15,19),(-19,-8),(6,-21),(23,11),(-24,17)]);mask=None;candidate_mask=None;extra={};reason='Known translation between two crops of the same original detailed scene.'
    if category=='zero':dx,dy=0,0
    elif category=='one_pixel':dx,dy=rng.choice([(1,0),(-1,0),(0,1),(0,-1),(1,-1)])
    elif category=='near_limit':dx,dy=rng.choice([(31,2),(-31,0),(2,-30),(25,23)])
    elif category=='boundary':dx,dy=rng.choice([(32,0),(0,-32)]);expected='FAILURE';reason='True translation is exactly at the configured 32-pixel boundary; classified outside certification by benchmark convention.'
    elif category=='out_of_bounds':dx,dy=rng.choice([(39,5),(-44,7),(0,49),(-35,-36)]);expected='FAILURE';reason='Unique true translation is moderately beyond the configured ±32-pixel range.'
    elif category=='large_out_of_bounds':dx,dy=rng.choice([(77,-8),(-89,42),(57,-93),(105,10)]);expected='FAILURE';reason='Unique true translation is far beyond the configured ±32-pixel range.'
    elif category in ['uniform','near_uniform']:
        full=solid(w+2*PADDING,h+2*PADDING,category=='near_uniform',seed);expected='AMBIGUOUS';reason='Uniform or effectively uniform scene lacks sufficient identifiable translation structure.'
    elif category.startswith('periodic_'):
        style=category.removeprefix('periodic_');full,vectors=repeated(w+2*PADDING,h+2*PADDING,style,seed);expected='AMBIGUOUS';dx,dy=rng.choice([(4,3),(-7,1),(5,-6),(0,0)]);extra['equivalent_translation_basis']=vectors;reason='The repeated pattern has multiple exact equivalent offsets inside the search range.'
    t=crop(full,w,h,0,0);c=crop(full,w,h,dx,dy)
    if category in ['recolor','exposure','lighting','style']:
        c=tone(c,category);reason+=' Candidate pixels also undergo a deterministic appearance change.'
    elif category=='blur':c=c.filter(ImageFilter.GaussianBlur(radius=1.1));reason+=' Candidate edges are softened by a mild deterministic blur.'
    elif category=='recolor_blur':c=tone(c,'recolor').filter(ImageFilter.GaussianBlur(radius=.75));reason+=' Candidate has both RGB and mild antialiasing changes.'
    elif category in ['occlusion','occlusion_mask']:
        d=ImageDraw.Draw(c);x=w//7+(index*29)%max(w//5,1);y=h//8;d.rounded_rectangle((x,y,x+w//4,y+h//5),radius=8,fill='#c69778');reason+=' An opaque foreground patch covers a modest fraction of the candidate.'
    if category in ['mask','occlusion_mask','separate_masks']:
        mask=coverage_mask((w,h),index);reason+=' Evidence is restricted by a target-frame inclusion mask.'
    if category=='separate_masks':
        candidate_mask=Image.new('L',(w,h),0);d=ImageDraw.Draw(candidate_mask);d.ellipse((w//8,h//9,round(w*.87),round(h*.91)),fill=255);reason+=' Candidate additionally has a distinct candidate-frame inclusion mask.'
    if category=='near_uniform':c=solid(w,h,True,seed+7);reason+=' Low-level variations in the two captures are independent.'
    if category=='unrelated':
        other=render(w+2*PADDING,h+2*PADDING,(family+3)%8,seed+13);c=crop(other,w,h,0,0);dx=dy=None;expected='FAILURE';reason='A different original scene with independent geometry is used as the candidate.'
    elif category=='local_motion':
        t=moving_foreground(t,(round(.12*w),round(.31*h)),index);c=moving_foreground(crop(full,w,h,0,0),(round(.30*w),round(.37*h)),index);dx=dy=None;expected='AMBIGUOUS';extra['background_dx']=0;extra['background_dy']=0;extra['foreground_dx']=round(.12*w)-round(.30*w);extra['foreground_dy']=round(.31*h)-round(.37*h);reason='A large foreground sign moves independently over a static detailed background; no single translation describes both reference and candidate.'
    elif category=='rotation':
        dx=dy=None;expected='FAILURE';angle=rng.choice([-13,11,17]);c=t.rotate(angle,Image.Resampling.BICUBIC,fillcolor=(149,146,141));extra['rotation_degrees']=angle;reason='A noticeable rotation is out of the translation-only model.'
    elif category=='scale':
        dx=dy=None;expected='FAILURE';factor=rng.choice([1.13,1.21,1.26]);sc=t.resize((round(w*factor),round(h*factor)),Image.Resampling.LANCZOS);x=(sc.width-w)//2;y=(sc.height-h)//2;c=sc.crop((x,y,x+w,y+h));extra['scale_factor']=factor;reason='A noticeable center scaling is out of the translation-only model.'
    return t,c,mask,candidate_mask,expected,dx,dy,reason,extra


def main():
    rng=random.Random(103786091);records=[];root=HERE/'fixtures'/'holdout';root.mkdir(parents=True,exist_ok=True)
    success=['zero','one_pixel','near_limit','translation','zero','one_pixel','near_limit','translation','recolor','exposure','lighting','style','blur','recolor_blur','recolor','lighting','occlusion','mask','occlusion_mask','separate_masks','occlusion','mask','occlusion_mask','separate_masks','translation','near_limit','one_pixel','translation','style','exposure','blur','recolor_blur']
    unsafe=['uniform','uniform','near_uniform','near_uniform','periodic_rectangular','periodic_rectangular','periodic_oblique','periodic_oblique','periodic_stripes','periodic_stripes','periodic_motif','periodic_motif','boundary','boundary','out_of_bounds','out_of_bounds','large_out_of_bounds','large_out_of_bounds','unrelated','unrelated','unrelated','local_motion','local_motion','local_motion','rotation','rotation','scale','scale']
    categories=success+unsafe;rng.shuffle(categories)
    for i,category in enumerate(categories):
        family=i%8;t,c,mask,candidate_mask,expected,dx,dy,reason,extra=case(family,category,i,rng);w,h=t.size;assert c.size==t.size
        if expected=='SUCCESS':assert max(abs(dx),abs(dy))<32
        if category in ['translation','zero','one_pixel','near_limit','mask','separate_masks','out_of_bounds','large_out_of_bounds','boundary']:
            x0,y0=max(0,dx),max(0,dy);x1,y1=min(w,w+dx),min(h,h+dy);a=np.asarray(t);b=np.asarray(c);assert np.array_equal(a[y0:y1,x0:x1],b[y0-dy:y1-dy,x0-dx:x1-dx])
            if expected=='SUCCESS':
                # Explicit uniqueness spot-check in axial neighborhoods and at common repeat periods.
                for ox,oy in [(-1,0),(1,0),(0,-1),(0,1),(12,0),(-16,0),(0,16)]:
                    ax,ay=dx+ox,dy+oy;px,py=max(0,ax),max(0,ay);qx,qy=min(w,w+ax),min(h,h+ay)
                    assert not np.array_equal(a[py:qy,px:qx],b[py-ay:qy-ay,px-ax:qx-ax])
        if category.startswith('periodic_'):
            a=np.asarray(t);b=np.asarray(c);count=0
            for vx,vy in extra['equivalent_translation_basis']:
                for sign in (-1,1):
                    ax,ay=dx+sign*vx,dy+sign*vy
                    if max(abs(ax),abs(ay))>32:continue
                    px,py=max(0,ax),max(0,ay);qx,qy=min(w,w+ax),min(h,h+ay)
                    assert np.array_equal(a[py:qy,px:qx],b[py-ay:qy-ay,px-ax:qx-ax]);count+=1
            assert count>=2
        id=hashlib.sha256(f'fresh-registration:{rng.getrandbits(128)}'.encode()).hexdigest()[:14];folder=root/id;folder.mkdir(exist_ok=True)
        for name,img in [('target',t),('candidate',c),('mask',mask),('candidate_mask',candidate_mask)]:
            if img is not None:assert img.size==(w,h);img.save(folder/f'{name}.png',compress_level=4)
        prefix=f'fixtures/holdout/{id}/';r={'id':id,'target':prefix+'target.png','candidate':prefix+'candidate.png','width':w,'height':h,'expected':expected,'dx':dx,'dy':dy,'category':category,'reason':reason,**extra}
        if expected=='AMBIGUOUS':r['dx_dy_unique']=False
        if mask is not None:r['mask']=prefix+'mask.png'
        if candidate_mask is not None:r['candidate_mask']=prefix+'candidate_mask.png'
        records.append(r)
    rng.shuffle(records);manifest={'schema_version':1,'split':'fresh-holdout','max_shift':32,'paths_relative_to':'.','coordinate_convention':'dx,dy move candidate pixels into target coordinates; positive dx is right and positive dy is down','expected_labels':{'SUCCESS':'known unique translating offset strictly inside max_shift','AMBIGUOUS':'no trustworthy unique translation','FAILURE':'known translation at or outside certification boundary, unrelated pair, or out-of-model nontranslation'},'mask_convention':'white = comparison included; black = comparison excluded; mask in target coordinates and optional candidate_mask in candidate coordinates','cases':records};(HERE/'holdout_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(len(records),{label:sum(r['expected']==label for r in records) for label in ['SUCCESS','AMBIGUOUS','FAILURE']})


if __name__=='__main__':main()
