#!/usr/bin/env python3
"""Independent given-landmark 2D similarity fixtures; native integer pixel centers."""
from pathlib import Path
import hashlib
import json
import math
import random

import numpy as np
from PIL import Image,ImageDraw,ImageFont

HERE=Path(__file__).resolve().parent
FONT=Path('/System/Library/Fonts/Supplemental')


def paper(w,h,seed,base):
    rng=np.random.default_rng(seed);coarse=Image.fromarray(rng.integers(30,220,size=(9,13),dtype=np.uint8));n=np.asarray(coarse.resize((w,h),Image.Resampling.BICUBIC),dtype=float)-128
    p=np.asarray(base,dtype=float)+n[:,:,None]*.08+rng.normal(0,.8,(h,w,1));return Image.fromarray(np.uint8(p.clip(0,255)))


class Board:
    def __init__(self,w,h,bg):
        self.w,self.h=w,h;self.base=bg;self.overlay=Image.new('RGBA',(w*2,h*2));self.d=ImageDraw.Draw(self.overlay)
    def p(self,p):return round(p[0]*self.w*2),round(p[1]*self.h*2)
    def b(self,b):return (*self.p(b[:2]),*self.p(b[2:]))
    def rect(self,b,col,r=0,outline=None,stroke=1):
        if r:self.d.rounded_rectangle(self.b(b),radius=round(r*self.w*2),fill=col,outline=outline,width=max(1,round(stroke*self.w/500*2)))
        else:self.d.rectangle(self.b(b),fill=col,outline=outline,width=max(1,round(stroke*self.w/500*2)))
    def line(self,pts,col,width=1):self.d.line([self.p(p) for p in pts],fill=col,width=max(1,round(width*self.w/500*2)),joint='curve')
    def ellipse(self,b,col,outline=None,width=1):self.d.ellipse(self.b(b),fill=col,outline=outline,width=max(1,round(width*self.w/500*2)))
    def poly(self,pts,col):self.d.polygon([self.p(p) for p in pts],fill=col)
    def text(self,pos,t,size,col,serif=False,bold=False):
        n=('Georgia Bold.ttf' if bold else 'Georgia.ttf') if serif else ('Arial Bold.ttf' if bold else 'Arial.ttf');f=ImageFont.truetype(str(FONT/n),max(9,round(size*self.w/500*2)));self.d.text(self.p(pos),t,font=f,fill=col)
    def finish(self):return Image.alpha_composite(self.base.convert('RGBA'),self.overlay.resize((self.w,self.h),Image.Resampling.LANCZOS)).convert('RGB')


def scene(w,h,family,seed):
    rng=random.Random(seed);palettes=[(233,219,196),(217,231,228),(230,228,215),(202,218,206),(242,224,208),(209,218,238),(226,211,188),(197,220,218),(238,231,205),(216,214,224)]
    c=Board(w,h,paper(w,h,seed,palettes[family]));ink=['#645544','#416a70','#586653','#496d58','#895b50','#535d86','#866749','#49786f','#756543','#726379'][family]
    if family==0:  # studio floor sketch
        c.text((.09,.1),'WORKSHOP / PLAN 05',13,ink,False,True)
        c.rect((.14,.28,.84,.83),None,.008,ink,3);c.line([(.42,.28),(.42,.57),(.84,.57)],ink,3);c.line([(.59,.57),(.59,.83)],ink,3)
        for p in [(.2,.34,.36,.48),(.52,.37,.77,.49),(.2,.64,.34,.77),(.67,.64,.79,.77)]:c.rect(p,'#c9b698',.006)
        c.text((.2,.51),'Bench',12,ink);c.text((.62,.49),'Studio',12,ink)
    elif family==1:  # nautical elevation of buoy structures
        c.text((.10,.10),'CHANNEL MARKERS',15,ink,False,True)
        for k in range(5):
            x=.16+k*.16;y=.40+rng.uniform(-.06,.08);col=rng.choice(['#ac775b','#8ca99a','#d2ba77']);c.poly([(x-.04,y+.1),(x+.04,y+.1),(x+.065,y+.25),(x-.065,y+.25)],col);c.line([(x,y+.12),(x,y-.08)],ink,2);c.poly([(x,y-.08),(x+.06,y-.05),(x,y-.02)],ink);c.text((x-.02,y+.27),str(rng.randrange(10,98)),13,ink)
        for k in range(4):c.line([(.1,.75+k*.04),(.89,.75+k*.04)],'#9bbab7',1)
    elif family==2:  # herbarium specimen cards
        c.text((.1,.10),'Specimen catalogue',24,ink,True,True)
        for k in range(6):
            x=.12+k%3*.25;y=.30+k//3*.28;c.rect((x,y,x+.22,y+.245),'#f1ecdb',.008,ink,1);c.line([(x+.11,y+.16),(x+.1,y+.04)],ink,2)
            for j in range(4):
                dx=x+.06+(j%2)*.07;dy=y+.04+j*.025;c.ellipse((dx,dy,dx+.075,dy+.036),rng.choice(['#94ab7c','#6d9676','#b0b582']))
            c.text((x+.018,y+.185),f'L-{rng.randrange(10,99)}',11,ink)
    elif family==3:  # hand drawn fern and mushrooms specimen sheet
        c.text((.09,.12),'Collected in rain',24,ink,True)
        for k in range(7):
            x=.15+k*.1;y=.48+rng.uniform(-.1,.1);col=rng.choice(['#a98165','#8ca27d','#c3a36a']);c.rect((x-.012,y+.05,x+.012,y+.23),'#b6ad98',.004);c.ellipse((x-.05,y,x+.05,y+.09),col)
        for k in range(8):
            x=.13+k*.10;y=.82;c.line([(x,y),(x+.008,y-.08),(x-.03,y-.12)],ink,1.3)
    elif family==4:  # fabric swatch card
        c.text((.10,.11),'Weave samples',26,ink,True,True)
        for k in range(6):
            x=.11+k%3*.26;y=.31+k//3*.27;c.rect((x,y,x+.22,y+.20),rng.choice(['#b78d74','#c9a995','#92a7a4','#d4b481']),.008)
            for j in range(9):c.line([(x+.015+j*.022,y+.015),(x+.015+j*.022,y+.18)],'#ddd1b9',1)
            c.text((x+.015,y+.213),f'{chr(65+k)} / {rng.randrange(12,99)}',10,ink)
    elif family==5:  # original geometric astronomy display
        c.text((.10,.10),'Luna / ephemeris',27,ink,True,True)
        for k in range(9):
            theta=k*math.tau/9;rx=.36+.02*math.sin(3*theta);x=.49+rx*math.cos(theta);y=.55+.29*math.sin(theta);r=.022+rng.uniform(.012,.036);c.ellipse((x-r,y-r,x+r,y+r),'#c4abd2',ink,1)
            c.line([(.49,.55),(x,y)],'#a5a9c5',1)
        c.ellipse((.42,.48,.56,.62),'#e1c99b',ink,2)
    elif family==6:  # artisan woodworking gauge display
        c.text((.1,.11),'Cut list / ash timber',24,ink,True,True)
        for k in range(5):
            x=.15+k*.145;y=.31+rng.uniform(-.05,.08);l=rng.uniform(.28,.49);c.rect((x,y,x+.094,y+l),rng.choice(['#cda57b','#aa8869','#e0ba8a']),.005,ink)
            for j in range(4):c.line([(x+.017+j*.018,y+.012),(x+.017+j*.018,y+l-.013)],'#937354',.8)
            c.text((x+.011,.84),str(rng.randrange(60,99)),12,ink)
    elif family==7:  # tide chart with irregular colored data lines
        c.text((.09,.10),'Tidal cycle / East creek',25,ink,True)
        for j in range(6):c.line([(.14,.28+j*.094),(.87,.28+j*.094)],'#98b9b4',1)
        for j,col in enumerate(['#517c7d','#aa8269','#74938e']):
            pts=[(.14+k*.016,.49+.14*math.sin(k*.23+j*.5)+.07*j+.027*math.cos(k*.76)) for k in range(46)];c.line(pts,col,2.4)
        c.text((.13,.79),'0h',11,ink);c.text((.8,.79),'24h',11,ink)
    elif family==8:  # decorative stamp blocks
        c.text((.1,.11),'Archivist / postal blocks',25,ink,True,True)
        for k in range(6):
            x=.12+k%3*.25;y=.31+k//3*.25;shape=rng.choice(['#a98e59','#88a19c','#c7987c']);c.rect((x,y,x+.19,y+.18),None,.012,ink,2);c.poly([(x+.09,y+.027),(x+.154,y+.09),(x+.09,y+.153),(x+.025,y+.09)],shape);c.text((x+.035,y+.185),str(rng.randrange(111,999)),11,ink)
    else:  # color-key legend and botanical watercolors
        c.text((.1,.10),'Pigment study / 04',25,ink,True,True)
        for k in range(8):
            x=.12+(k%4)*.20;y=.3+(k//4)*.28;col=rng.choice(['#a68bad','#a5b7a5','#c6a592','#aaa5ca']);c.ellipse((x,y,x+.14,y+.14),col);c.line([(x+.035,y+.12),(x+.10,y+.035)],'#eadfce',1.8);c.text((x+.022,y+.17),f'P{rng.randrange(14,79)}',12,ink)
    return c.finish()


def matrix_for(w,h,rw,rh,scale,angle,delta,kind):
    theta=math.radians(angle);a=scale*math.cos(theta);b=scale*math.sin(theta);m=np.array([[a,-b],[b,a]])
    if kind=='reflection':m=m@np.array([[-1,0],[0,1]])
    if kind=='shear':m=np.array([[1,.34],[.12,.72]])@m
    t=np.array([(rw-1)/2,(rh-1)/2])+delta-m@np.array([(w-1)/2,(h-1)/2]);return m,t


def warp(candidate,m,t,reference_size,candidate_mask,reference_mask):
    """Independent bilinear resampling at explicitly integer-valued pixel centers."""
    rw,rh=reference_size;cw,ch=candidate.size;yy,xx=np.meshgrid(np.arange(rh),np.arange(rw),indexing='ij');coords=np.stack([xx-t[0],yy-t[1]],axis=-1)@np.linalg.inv(m).T
    sx,sy=coords[:,:,0],coords[:,:,1];geometric=(sx>=0)&(sx<=cw-1)&(sy>=0)&(sy<=ch-1)
    xx0=np.clip(np.floor(sx).astype(int),0,cw-1);yy0=np.clip(np.floor(sy).astype(int),0,ch-1);xx1=np.minimum(xx0+1,cw-1);yy1=np.minimum(yy0+1,ch-1)
    fx=(sx-xx0)[:,:,None];fy=(sy-yy0)[:,:,None];p=np.asarray(candidate,dtype=np.float32)
    rgb=(p[yy0,xx0]*(1-fx)+p[yy0,xx1]*fx)*(1-fy)+(p[yy1,xx0]*(1-fx)+p[yy1,xx1]*fx)*fy
    rgb=np.where(geometric[:,:,None],rgb,np.array([237,236,230]));im=Image.fromarray(np.uint8(np.clip(np.rint(rgb),0,255)))
    support=geometric.copy()
    if candidate_mask is not None:
        cx=np.clip(np.floor(sx+.5).astype(int),0,cw-1);cy=np.clip(np.floor(sy+.5).astype(int),0,ch-1);support&=np.asarray(candidate_mask)[cy,cx]>0
    if reference_mask is not None:support&=np.asarray(reference_mask)>0
    return im,Image.fromarray(np.uint8(support)*255),geometric


def mask_for(size,index):
    w,h=size;m=Image.new('L',size,255);d=ImageDraw.Draw(m)
    d.rectangle((0,0,w-1,round(h*.05)),fill=0);d.rectangle((0,0,round(w*.04),h-1),fill=0)
    if index%2:d.ellipse((round(w*.60),round(h*.22),round(w*.79),round(h*.40)),fill=0)
    else:d.rectangle((round(w*.21),round(h*.54),round(w*.36),round(h*.64)),fill=0)
    return m


def points_for(size,refsize,m,t,candidate_mask,refmask,rng,category):
    w,h=size;rw,rh=refsize;eligible=[]
    cm=np.asarray(candidate_mask) if candidate_mask else None;rm=np.asarray(refmask) if refmask else None
    for y in np.linspace(.08*h,.92*h,19):
        for x in np.linspace(.08*w,.92*w,23):
            p=np.array([round(x,3),round(y,3)]);q=m@p+t;ix,iy=np.rint(p).astype(int);jx,jy=np.rint(q).astype(int)
            if not (7<=jx<rw-7 and 7<=jy<rh-7):continue
            if cm is not None and not np.all(cm[iy-2:iy+3,ix-2:ix+3]):continue
            if rm is not None and not np.all(rm[jy-2:jy+3,jx-2:jx+3]):continue
            eligible.append(p)
    assert len(eligible)>25
    arr=np.array(eligible);center=arr.mean(axis=0)
    if category=='collinear':
        row=sorted(set(float(p[1]) for p in eligible),key=lambda y:abs(y-center[1]));pts=[]
        for y in row:
            line=[p for p in eligible if p[1]==y]
            if len(line)>=5:pts=[line[0],line[len(line)//4],line[len(line)//2],line[-2],line[-1]];break
        assert len(pts)==5
    elif category=='clustered':
        # Several points over a subpixel-sized region; mathematically underconstrained at manual precision.
        mid=arr[np.argmin(np.linalg.norm(arr-center,axis=1))];pts=[mid+np.array(d) for d in [(0,0),(.3,.1),(.4,-.2),(-.3,.3),(-.2,-.25)]]
    else:
        # Farthest point sampling creates spread even on partial crops and masked overlaps.
        first=arr[np.argmax(np.linalg.norm(arr-center,axis=1))];pts=[first]
        count=8 if category in ['noisy','outlier','wrong_mapping','masked_noisy'] else 6
        for _ in range(count-1):
            dist=np.min(np.stack([np.linalg.norm(arr-p,axis=1) for p in pts]),axis=0);pts.append(arr[np.argmax(dist)])
    q=[m@p+t for p in pts]
    if category in ['noisy','masked_noisy','clustered']:
        q=[z+np.array([rng.uniform(-.38,.38),rng.uniform(-.38,.38)]) for z in q]
    if category=='outlier':q[-1]=q[-1]*0.55+q[1]*0.45
    if category=='wrong_mapping':q[1],q[-1]=q[-1].copy(),q[1].copy();q[3],q[4]=q[4].copy(),q[3].copy()
    return [{'candidate':[round(float(v),5) for v in p],'reference':[round(float(v),5) for v in z]} for p,z in zip(pts,q)]


def min_similarity_residual(points):
    rows=[];obs=[]
    for p in points:
        x,y=p['candidate'];u,v=p['reference'];rows.extend([[x,-y,1,0],[y,x,0,1]]);obs.extend([u,v])
    rows=np.asarray(rows);obs=np.asarray(obs);fit=np.linalg.lstsq(rows,obs,rcond=None)[0];err=np.linalg.norm((rows@fit-obs).reshape(-1,2),axis=1);return float(np.sqrt(np.mean(err**2))),float(err.max())


def bounds(mask):
    y,x=np.nonzero(np.asarray(mask));return None if not len(x) else [int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)]


def build_case(split,family,category,index,rng):
    w,h=rng.choice([(296,242),(381,265),(440,320),(512,358),(315,390)]);rw,rh=rng.choice([(372,310),(420,368),(525,398),(470,520),(610,450)])
    candidate=scene(w,h,family,rng.randrange(2**32));scale=rng.choice([.57,.73,.92,1.17,1.42,1.83]);angle=rng.choice([-38,-25,-7,11,23,36,43]);delta=np.array([rng.uniform(-24,24),rng.uniform(-22,22)])
    if category=='exact_translation':scale,angle=1,0;delta=np.array([9.,-11.])-np.array([(rw-w)/2,(rh-h)/2]);
    if category=='subpixel_translation':scale,angle=1,0;delta=np.array([3.21,-7.68])
    if category=='half_scale':scale,angle=.5,rng.choice([-20,20]);
    if category=='double_scale':scale,angle=2,rng.choice([-22,22]);
    if category=='rotation_large':angle=rng.choice([-45,45]);scale=rng.choice([.8,1.2]);
    if category=='partial_crop':scale=1.65;angle=31;delta=np.array([rw*.11,-rh*.07]);
    kind=category if category in ['reflection','shear'] else 'similarity';m,t=matrix_for(w,h,rw,rh,scale,angle,delta,kind)
    cand_mask=mask_for((w,h),index) if category in ['masks','masked_noisy','partial_crop','stylized_masks'] else None
    refmask=mask_for((rw,rh),index+1) if category in ['masks','masked_noisy','partial_crop','stylized_masks','ref_mask_only'] else None
    reference,support,geometric=warp(candidate,m,t,(rw,rh),cand_mask,refmask)
    if category in ['stylized','stylized_masks']:
        p=np.asarray(reference,dtype=float);p=(p-128)*np.array([.95,1.05,.85])+128+np.array([9,-3,13]);reference=Image.fromarray(np.uint8(np.clip(np.rint(p/3)*3,0,255)))
    points=points_for((w,h),(rw,rh),m,t,cand_mask,refmask,rng,category)
    expected='ACCEPT';reason='Known global similarity, with exact well-spread point correspondences.'
    if category in ['noisy','masked_noisy']:reason='Known similarity with redundant well-spread correspondences and small bounded manual-click perturbations.'
    elif category in ['collinear','clustered']:expected='UNCERTAIN';reason='Given points are geometrically degenerate for robust manual certification: '+category+'.'
    elif category in ['outlier','wrong_mapping']:expected='REJECT';reason='Given landmark pairings contain deliberately inconsistent correspondences with a large global similarity residual.'
    elif category in ['reflection','shear']:expected='REJECT';reason='Reference is generated with a deliberately out-of-model affine transform; the true pairs cannot be fit by orientation-preserving similarity with small residual.'
    elif category in ['masks','partial_crop','ref_mask_only','stylized_masks']:reason='Known similarity under partial overlap and/or explicit inclusion masks; all pairs remain valid in both native frames.'
    elif category=='stylized':reason='Known similarity, with RGB recoloring and appearance quantization applied to the reference.'
    rms,maxerr=min_similarity_residual(points)
    if expected=='ACCEPT':assert rms<.6 and maxerr<1
    if expected=='REJECT':assert rms>6 and maxerr>12,(category,rms,maxerr)
    for p in points:
        for xy,size,mask in [(p['candidate'],candidate.size,cand_mask),(p['reference'],reference.size,refmask)]:
            x,y=np.rint(xy).astype(int);assert 0<=x<size[0] and 0<=y<size[1]
            if mask is not None:assert np.asarray(mask)[y,x]>0
    if category in ['exact_translation']:assert np.allclose(t,np.rint(t))
    return candidate,reference,cand_mask,refmask,support,geometric,points,expected,reason,m,t,kind,scale,angle,rms,maxerr


def generate(split,families,categories,seed):
    rng=random.Random(seed);records=[];root=HERE/'fixtures'/split;root.mkdir(parents=True,exist_ok=True)
    categories=list(categories);rng.shuffle(categories)
    for i,category in enumerate(categories):
        candidate,reference,cm,rm,support,geometric,points,expected,reason,m,t,kind,scale,angle,rms,maxerr=build_case(split,families[i%len(families)],category,i,rng)
        id=hashlib.sha256(f'landmarks:{split}:{rng.getrandbits(128)}'.encode()).hexdigest()[:14];folder=root/id;folder.mkdir(exist_ok=True)
        for name,im in [('candidate',candidate),('reference',reference),('candidate_mask',cm),('mask',rm),('expected_overlap_mask',support)]:
            if im is not None:im.save(folder/f'{name}.png',compress_level=4)
        (folder/'points.json').write_text(json.dumps({'schema_version':1,'points':points},indent=2)+'\n')
        prefix=f'fixtures/{split}/{id}/';matrix=[float(m[0,0]),float(m[0,1]),float(t[0]),float(m[1,0]),float(m[1,1]),float(t[1])];record={'id':id,'reference':prefix+'reference.png','target':prefix+'reference.png','candidate':prefix+'candidate.png','points':prefix+'points.json','width':reference.width,'height':reference.height,'candidate_width':candidate.width,'candidate_height':candidate.height,'reference_width':reference.width,'reference_height':reference.height,'expected':expected,'category':category,'reason':reason,'generating_affine_matrix':matrix,'matrix':matrix if kind=='similarity' else None,'ground_truth_similarity':{'a':float(m[0,0]),'b':float(m[1,0]),'tx':float(t[0]),'ty':float(t[1]),'scale':scale,'rotation_degrees':angle} if kind=='similarity' else None,'noisy':category in ['noisy','masked_noisy','clustered'],'points_exact':category not in ['noisy','masked_noisy','clustered','outlier','wrong_mapping'],'minimum_similarity_fit_rms':rms,'minimum_similarity_fit_max_error':maxerr,'expected_overlap_mask':prefix+'expected_overlap_mask.png','expected_overlap_bounds':bounds(support),'expected_overlap_pixels':int(np.count_nonzero(np.asarray(support))),'geometric_overlap_pixels':int(np.count_nonzero(geometric))}
        if cm is not None:record['candidate_mask']=prefix+'candidate_mask.png'
        if rm is not None:record['mask']=prefix+'mask.png';record['reference_mask']=record['mask']
        records.append(record)
    rng.shuffle(records);manifest={'schema_version':1,'split':split,'paths_relative_to':'.','coordinate_convention':'native decoded integer pixel centers, top-left (0,0); candidate-to-reference row-major matrix [m00,m01,tx,m10,m11,ty]','mask_convention':'white included; black excluded; mask in reference coordinates; candidate_mask in candidate coordinates; expected_overlap_mask = both masks and inverse-warp center support (0 <= x <= w-1, 0 <= y <= h-1), candidate mask sampled nearest center','bounds_convention':'[x0,y0,x1,y1), exclusive high bounds','expected_labels':{'ACCEPT':'reliable well-spread valid similarity correspondences','UNCERTAIN':'degenerate manual pairs lack spread for robust certification','REJECT':'inconsistent or out-of-model correspondences with clearly large minimum similarity residual'},'cases':records};(HERE/f'{split}_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(split,len(records),{label:sum(r['expected']==label for r in records) for label in ['ACCEPT','UNCERTAIN','REJECT']})


if __name__=='__main__':
    generate('dev',[0,1,2],['exact_translation','half_scale','noisy','masks','rotation_large','clustered','outlier','reflection'],7359913)
    generate('holdout',[3,4,5,6,7,8,9],['exact_translation','subpixel_translation','half_scale','half_scale','double_scale','double_scale','rotation_large','rotation_large','partial_crop','partial_crop','masks','masked_noisy','noisy','stylized','stylized_masks','ref_mask_only','noisy','masks','collinear','collinear','clustered','clustered','outlier','outlier','wrong_mapping','wrong_mapping','reflection','shear'],93502159)

    from add_eroded_support import produce
    produce()
