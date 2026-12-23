#!/usr/bin/env python3
"""Frozen-policy stress fixtures, generated from original procedural images and intended edits."""
from pathlib import Path
import hashlib
import json
import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE=Path(__file__).resolve().parent
FONT=Path('/System/Library/Fonts/Supplemental')
LANCZOS=Image.Resampling.LANCZOS
BICUBIC=Image.Resampling.BICUBIC


def smooth_noise(rng,w,h,grid):
    coarse=Image.fromarray(np.uint8(rng.integers(10,246,size=(max(2,round(grid*h/w)),grid))))
    return np.asarray(coarse.resize((w,h),BICUBIC),dtype=np.float32)/127.5-1


def natural_background(w,h,scene,seed):
    rng=np.random.default_rng(seed)
    x,y=np.meshgrid(np.linspace(0,1,w,dtype=np.float32),np.linspace(0,1,h,dtype=np.float32))
    n1=smooth_noise(rng,w,h,8);n2=smooth_noise(rng,w,h,25);n3=smooth_noise(rng,w,h,79)
    fine=rng.normal(0,.29,(h,w)).astype(np.float32)
    def blend(c1,c2,a):
        a=np.clip(a,0,1)[:,:,None]
        return np.array(c1,dtype=np.float32)*(1-a)+np.array(c2,dtype=np.float32)*a
    if scene==0:  # flowing river surface with reflections
        a=.33+.35*n1+.31*np.sin(x*11+y*7+n2*.5)+.1*n2
        rgb=blend((34,66,71),(135,168,158),a)
        ripples=np.sin(y*105+n1*6+x*11)*np.sin(x*7+n2)*(.6+.4*np.sin(y*4))
        rgb+=((n3*5+fine*4+ripples*11))[:,:,None]
    elif scene==1:  # weave, overlapping warm/cool threads
        a=.5+.3*n1+.15*np.sin(x*10-y*6)+.09*n2
        rgb=blend((86,76,108),(195,154,139),a)
        thread=np.sin(x*340)*np.sin(y*260)*10+np.sin(x*170+y*260)*3
        rgb+=(thread+n3*7+n2*4+fine*4)[:,:,None]
    elif scene==2:  # basalt marbling, bands of fine mineral veins
        a=.54+.28*n1+.13*n2
        rgb=blend((45,46,52),(160,162,165),a)
        veins=np.exp(-np.power(np.sin(x*12+y*9+n1*5+n2),2)*135)*19
        rgb+=(veins+n3*7+fine*3)[:,:,None]
    elif scene==3:  # delta marsh aerial, soil and branching tidal water
        channel=np.abs(np.sin(y*8+x*5+n1*2.7))
        a=.36+.3*n1+.22*n2+.04*n3; rgb=blend((88,97,46),(170,145,91),a)
        water=blend((47,105,117),(125,163,156),.5+.32*n2+.12*n3)
        m=np.clip((.23-channel)*18,0,1)[:,:,None]; rgb=rgb*(1-m)+water*m
        rgb+=(fine*7+n3*6)[:,:,None]
    elif scene==4:  # macro leaf, curved veins on irregular illuminated surface
        a=.47+.35*n1+.23*n2+.1*np.sin(x*5-y*3);rgb=blend((43,76,48),(166,190,103),a)
        vein=np.abs(y-.56-x*.15+.12*np.sin(x*7)); ridges=np.exp(-vein*54)*27
        lateral=np.exp(-np.abs(np.sin((x+y*1.6+n1*.14)*31))*15)*6
        rgb+=(ridges+lateral+n3*7+fine*4)[:,:,None]
    elif scene==5:  # bright frosted-glass gradient with subtle patterned light
        a=.35+.33*x+.18*y+.16*n1;rgb=blend((184,205,216),(242,221,186),a)
        rgb+=(n2*3+n3*2+fine*2)[:,:,None]
    elif scene==6:  # warm recycled paper
        a=.46+.35*n1+.1*n2;rgb=blend((205,194,163),(246,241,222),a)
        rgb+=(n3*2+fine*4)[:,:,None]
    else:  # deep twilight with soft bands of light
        a=.3+.3*x+.12*np.sin(y*8+n1)+.09*n2;rgb=blend((25,28,49),(98,107,148),a)
        rgb+=(n3*5+fine*3)[:,:,None]
    return Image.fromarray(np.uint8(np.clip(rgb,0,255)))


class Scene:
    def __init__(self,w,h,bg):
        self.w,self.h=w,h;self.base=bg;self.layer=Image.new('RGBA',(w*2,h*2));self.draw=ImageDraw.Draw(self.layer)
    def pt(self,p):return (round(p[0]*self.w),round(p[1]*self.h))
    def box(self,b):return (*self.pt(b[:2]),*self.pt(b[2:]))
    def q(self,p):return tuple(v*2 for v in self.pt(p))
    def qb(self,b):return tuple(v*2 for v in self.box(b))
    def rect(self,b,fill,r=0,outline=None,width=1):
        if r:self.draw.rounded_rectangle(self.qb(b),radius=round(r*self.w*2),fill=fill,outline=outline,width=max(1,round(width*self.w/720*2)))
        else:self.draw.rectangle(self.qb(b),fill=fill,outline=outline,width=max(1,round(width*self.w/720*2)))
    def line(self,pts,col,width):self.draw.line([self.q(p) for p in pts],fill=col,width=max(1,round(width*self.w/720*2)),joint='curve')
    def text(self,pos,t,s,col,bold=False,serif=False,anchor=None):
        font=FONT/('Georgia Bold.ttf' if serif and bold else 'Georgia.ttf' if serif else 'Arial Bold.ttf' if bold else 'Arial.ttf')
        self.draw.text(self.q(pos),t,font=ImageFont.truetype(str(font),max(10,round(s*self.w/720*2))),fill=col,anchor=anchor)
    def ellipse(self,b,fill,outline=None,width=1):self.draw.ellipse(self.qb(b),fill=fill,outline=outline,width=max(1,round(width*self.w/720*2)))
    def curve(self,c,rx,ry,col,width,phase=0):
        points=[(c[0]+rx*math.cos(a+phase),c[1]+ry*math.sin(a+phase)) for a in np.linspace(0,math.tau,100)]
        self.line(points,col,width)
    def finish(self):return Image.alpha_composite(self.base.convert('RGBA'),self.layer.resize((self.w,self.h),LANCZOS)).convert('RGB')


def rendered(w,h,scene,i):
    c=Scene(w,h,natural_background(w,h,scene,8017+scene*101+i*37))
    tones=[('#f8ebd3','#bdd4c6'),('#f4decf','#c4a0ad'),('#efeee7','#aeadb5'),('#f8e6ab','#d9ead5'),('#f3f5cb','#d0e7b5'),('#314963','#68889c'),('#524c40','#a28d67'),('#ecedf8','#a7b6dc')]
    foreground,accent=tones[scene]
    if scene < 5:
        names=['WATER STUDIES','THREAD / FORM','MINERAL ARCHIVE','TIDAL FIELDNOTES','LEAF ATLAS']; subs=['Current and reflection','Natural dyed linen','Slate section 08','Aerial survey no. 5','Lamina and venation']
        c.rect((.035,.035,.965,.965),None,outline=accent,width=1.2)
        c.rect((.063,.068,.405,.237),(15,23,26,155) if scene!=1 else (47,31,42,165),.008)
        c.text((.083,.089),names[scene],13,foreground,True)
        c.text((.083,.131),subs[scene],24,foreground,False,True)
        c.text((.083,.189),f'PLATE {scene+1:02} / {i+1:02}',11,accent)
        c.rect((.68,.78,.935,.925),(19,28,30,138),.008)
        c.line([(.706,.865),(.91,.865)],foreground,2)
        for k in range(5):c.line([(.706+k*.051,.847),(.706+k*.051,.876)],foreground,1.3)
        c.text((.707,.894),f'SAMPLE {i+17:03}',10,foreground,True)
        broad=(.075,.26,.61,.785); inner=(.37,.46); outside=(.957,.52); move=(.75,.31)
    elif scene==5:
        c.rect((.065,.08,.935,.91),(251,251,246,170),.022)
        c.text((.096,.125),'Air quality / studio',31,foreground,True)
        c.text((.096,.202),'24 h mean  •  Tuesday',15,'#657787')
        c.rect((.092,.27,.68,.72),(230,239,242,196),.017)
        for k in range(6): c.line([(.14,.34+k*.064),(.625,.34+k*.064)],'#c6d6dc',1)
        pts=[(.14+k*.009,.51+.11*math.sin(k*.18+i*.033)+.035*math.cos(k*.73)) for k in range(54)]
        c.line(pts,'#4a8ba9',3); c.text((.13,.77),'Indoor',15,foreground,True);c.text((.32,.765),f'{27+i%8} μg/m³',27,foreground,True)
        c.text((.74,.34),'Guide',16,foreground,True)
        c.text((.74,.42),'0–35  Good',15,'#526e6b'); c.text((.74,.49),'36+  Fair',15,'#a08756')
        broad=(.09,.27,.68,.72);inner=(.44,.47);outside=(.03,.82);move=(.81,.68)
    elif scene==6:
        c.rect((.055,.056,.945,.94),None,outline='#b2a488',width=1.4)
        c.text((.10,.10),'LETTERPRESS',15,foreground,True)
        c.text((.10,.154),'A small study in type',34,foreground,True,True)
        for k in range(4):
            c.text((.11,.34+k*.113),['A — The ascending stroke','B — Curvature and light','C — An open counter','D — Strong verticals'][k],20,foreground,False,True)
            c.line([(.106,.412+k*.113),(.655,.412+k*.113)],accent,1)
        c.text((.76,.49),'Aa',62,foreground,False,True);c.text((.745,.68),'FIG. 12',12,accent,True)
        broad=(.095,.3,.665,.8);inner=(.24,.467);outside=(.975,.15);move=(.825,.825)
    else:
        c.rect((.06,.07,.94,.935),(12,23,51,100),.017)
        c.text((.09,.12),'Observations',29,foreground,True,True); c.text((.09,.195),'Sky atlas / equatorial field',15,accent)
        for k in range(14):
            x=.14+k*.032;y=.32+(.41*math.sin(k*1.65+i*.15)+.43)*.49
            c.ellipse((x-.003,y-.004,x+.003,y+.004),foreground)
        for k in range(6):
            c.curve((.38,.47),.21-k*.026,.25-k*.030,accent,1.3,k*.11)
        c.text((.74,.42),'19:13',30,foreground);c.text((.74,.49),'Azimuth 142°',14,accent)
        c.text((.105,.82),f'VIEW {i+1:02}',12,accent,True)
        broad=(.1,.245,.65,.76);inner=(.32,.41);outside=(.95,.18);move=(.8,.73)
    # Rerender a small vector marker on top of a textured or gradient background.
    base=c.finish()
    return base,{'broad':c.box(broad),'inner':c.pt(inner),'outside':c.pt(outside),'move':c.pt(move),'foreground':foreground,'accent':accent}


def marker(base,spec,dpr,offset):
    im=Image.new('RGBA',(base.width*2,base.height*2));d=ImageDraw.Draw(im)
    x,y=spec['move'];x=(x+offset[0])*2;y=(y+offset[1])*2;r=round(8*dpr*2);col=spec['foreground']
    d.arc((x-r,y-r,x+r,y+r),25,330,fill=col,width=round(1.7*dpr*2));d.line([(x-r*0.4,y),(x,y+r*.35),(x+r*.48,y-r*.38)],fill=col,width=round(1.5*dpr*2),joint='curve')
    return Image.alpha_composite(base.convert('RGBA'),im.resize(base.size,LANCZOS)).convert('RGB')


def patch(image,bbox,edit,feather=True):
    x0,y0,x1,y1=bbox;p=np.asarray(image.crop(bbox)).astype(np.float32);h,w=p.shape[:2]
    if feather:
        y,x=np.meshgrid(np.linspace(-1,1,h),np.linspace(-1,1,w),indexing='ij');a=np.clip((1-np.maximum(np.abs(y),np.abs(x)))*6,0,1)
    else:a=np.ones((h,w))
    edited=p+np.asarray(edit(p),dtype=np.float32)*a[:,:,None];out=image.copy();out.paste(Image.fromarray(np.uint8(np.clip(np.rint(edited),0,255))),(x0,y0));return out


def color_error(image,bbox,strength,kind):
    def action(p):
        if kind==0:return strength*np.array([.85,-.55,.65])
        if kind==1:return (128-p)*strength/68
        if kind==2:return -strength*(.6+.4*p/255)
        return strength*(.9-.5*p/255)
    return patch(image,bbox,action)


def local_box(point,extent,size):
    x,y=point;w,h=extent;return max(0,x-w//2),max(0,y-h//2),min(size[0],x+(w+1)//2),min(size[1],y+(h+1)//2)


def deliberate_mark(image,point,extent,kind,strength):
    bbox=local_box(point,extent,image.size);x0,y0,x1,y1=bbox
    area=np.asarray(image.crop(bbox),dtype=np.float32)
    mid=area.mean();direction=1 if mid<130 else -1
    if kind=='diffuse':
        out=patch(image,bbox,lambda p:direction*strength,True)
    elif kind=='texture-loss':
        out=patch(image,bbox,lambda p:(np.median(p,axis=(0,1))-p)*.95+direction*strength,True)
    else:
        out=image.copy();layer=Image.new('RGBA',(2*(x1-x0),2*(y1-y0)));dr=ImageDraw.Draw(layer)
        color=tuple(np.uint8(np.clip(np.median(area,axis=(0,1))+direction*strength,0,255)))+(255,)
        if kind=='speck':dr.ellipse((1,1,layer.width-2,layer.height-2),fill=color)
        elif kind=='scratch':dr.line([(0,layer.height-1),(layer.width-1,0)],fill=color,width=max(2,layer.height//3))
        else:dr.rounded_rectangle((1,1,layer.width-2,layer.height-2),radius=max(1,layer.height//3),fill=color)
        region=Image.alpha_composite(out.crop(bbox).convert('RGBA'),layer.resize((x1-x0,y1-y0),LANCZOS)).convert('RGB');out.paste(region,(x0,y0))
    return out,bbox


def exact_bounds(a,b):
    y,x=np.nonzero(np.any(np.asarray(a)!=np.asarray(b),axis=2));return None if not len(x) else [int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)]


def make_case(base,spec,dpr,category,index,rng):
    target=marker(base,spec,dpr,(0,0));box=spec['broad'];kind=index%4;bad=color_error(target,box,22+index%12,kind);verybad=color_error(target,box,45+index%17,kind)
    mask=None;harmful=[];expected='PASS'
    if category=='partial_geometric_edge':
        before=marker(base,spec,dpr,(round(8*dpr),round(-4*dpr)));after=marker(base,spec,dpr,(round(2*dpr),-dpr))
        reason='The anti-aliased curved marker moves closer to its intended position over the same textured background.'
    elif category=='complete_small_fix':
        p=spec['outside'];before,_=deliberate_mark(target,p,(max(2,dpr*2),max(2,dpr*2)),'speck',50);after=target.copy();reason='A deliberate very small spot near the frame edge is completely removed.'
    elif category=='diffuse_correction':
        before=verybad;after=color_error(target,box,3,kind);reason='The broad gradient or textured region is corrected almost completely, preserving texture.'
    elif category=='narrow_inclusion_mask':
        before=bad;after,_=deliberate_mark(target,spec['outside'],(14*dpr,9*dpr),'scratch',90)
        x,y=spec['inner'];include=local_box((x,y),(24*dpr,18*dpr),target.size);mask=Image.new('L',target.size,0)
        ImageDraw.Draw(mask).rectangle((include[0],include[1],include[2]-1,include[3]-1),fill=255);reason='The small included area is fully corrected; changes elsewhere are outside the comparison mask.'
    elif category=='mask_near_border':
        before=bad;after,excluded=deliberate_mark(target,spec['outside'],(9*dpr,8*dpr),'scratch',100)
        mask=Image.new('L',target.size,255);ImageDraw.Draw(mask).rectangle((excluded[0],excluded[1],excluded[2]-1,excluded[3]-1),fill=0);reason='The broad component is corrected and the new artifact at the edge is excluded by an explicit mask.'
    elif category=='incidental_quantization':
        before=target.copy();source=np.random.default_rng(rng.randrange(2**32));noise=source.choice([-1,0,1],p=[.12,.76,.12],size=(target.height,target.width));after=Image.fromarray(np.uint8(np.clip(np.asarray(target).astype(np.int16)+noise[:,:,None],0,255)));expected='NEUTRAL';reason='Only one-level luminance quantization varies on a static textured image.'
    elif category=='repeat':
        before=bad;after=before.copy();expected='NEUTRAL';reason='The candidate repeats the same imperfect capture exactly.'
    elif category=='mixed_small_correct':
        before=verybad;after,bounds=deliberate_mark(target,spec['outside'],(rng.choice([2,4,7])*dpr,rng.choice([2,3,6])*dpr),'speck',55);harmful=[{'bounds':list(bounds),'region':'correct','kind':'new small spot'}];expected='REJECT';reason='A real broad correction introduces a small visually incorrect spot near the previously matching image border.'
    elif category=='mixed_texture_wrong':
        before=bad;after,bounds=deliberate_mark(target,spec['inner'],(rng.choice([5,12,22])*dpr,rng.choice([4,8,15])*dpr),'texture-loss',52);harmful=[{'bounds':list(bounds),'region':'wrong','kind':'new flattened texture patch'}];expected='REJECT';reason='The incorrect textured region is broadly corrected but acquires a localized patch that destroys texture and changes its tone.'
    elif category=='mixed_diffuse_correct':
        before=verybad;w=24*dpr;h=37*dpr;x,y=spec['outside'];x=max(w//2,min(target.width-w//2,x));y=max(h//2,min(target.height-h//2,y));after,bounds=deliberate_mark(target,(x,y),(w,h),'diffuse',14);harmful=[{'bounds':list(bounds),'region':'correct','kind':'diffuse low-contrast blemish'}];expected='REJECT';reason='An unintended gradual blemish appears in a previously correct region while the broad intended edit is improved.'
    elif category=='mixed_marker_removed':
        before=verybad;after=base.copy();changed=exact_bounds(target,after);harmful=[{'bounds':changed,'region':'correct','kind':'deleted anti-aliased curved icon'}];expected='REJECT';reason='The broad correction removes an existing intended curved marker outside the edited region.'
    elif category=='masked_included_defect':
        before=bad;after,bounds=deliberate_mark(target,spec['outside'],(5*dpr,6*dpr),'scratch',100);mask=Image.new('L',target.size,0);draw=ImageDraw.Draw(mask);x0,y0,x1,y1=bounds;draw.rectangle((max(0,x0-9*dpr),max(0,y0-9*dpr),min(target.width-1,x1+9*dpr),min(target.height-1,y1+9*dpr)),fill=255)
        x,y=spec['inner'];include=local_box((x,y),(22*dpr,16*dpr),target.size);draw.rectangle((include[0],include[1],include[2]-1,include[3]-1),fill=255);harmful=[{'bounds':list(bounds),'region':'correct','kind':'artifact inside included mask island'}];expected='REJECT';reason='A deliberate new scratch lies in one mask island, even though the other included small island is corrected.'
    elif category=='diffuse_worsening':
        before=bad;after=verybad;harmful=[{'bounds':list(box),'region':'wrong','kind':'broad color worsening'}];expected='REJECT';reason='The already incorrect photographic or gradient component becomes substantially more incorrect.'
    else:raise ValueError(category)
    return target,before,after,mask,expected,reason,harmful


def validate(target,before,after,mask,category,harmful):
    t,b,a=map(np.asarray,(target,before,after));assert t.shape==b.shape==a.shape
    for h in harmful:
        x0,y0,x1,y1=h['bounds'];previous=b[y0:y1,x0:x1];ref=t[y0:y1,x0:x1];edit=a[y0:y1,x0:x1]
        assert np.any(ref!=edit),(category,h)
        if h['region']=='correct':assert np.array_equal(previous,ref),(category,h)
        else:assert np.any(previous!=ref),(category,h)
        if mask is not None:assert np.all(np.asarray(mask)[y0:y1,x0:x1]==255)
    if category=='partial_geometric_edge':assert np.abs(a.astype(np.int16)-t).sum()<np.abs(b.astype(np.int16)-t).sum()
    if category in ['narrow_inclusion_mask','mask_near_border']:assert np.array_equal(t[np.asarray(mask)>0],a[np.asarray(mask)>0])


def main():
    rng=random.Random(9267153);cases=[];root=HERE/'fixtures'/'stress-holdout';root.mkdir(parents=True,exist_ok=True)
    for scene in range(8):
        pos=['partial_geometric_edge','complete_small_fix','diffuse_correction',['narrow_inclusion_mask','incidental_quantization','mask_near_border','repeat'][scene%4]]
        neg=['mixed_small_correct','mixed_texture_wrong',['mixed_diffuse_correct','mixed_marker_removed'][scene%2],['masked_included_defect','diffuse_worsening'][scene%2]]
        categories=pos+neg;rng.shuffle(categories)
        for index,category in enumerate(categories):
            dpr=1+(scene+index)%3;css=(rng.choice([385,426,512]),rng.choice([274,312,348]));w,h=(css[0]*dpr,css[1]*dpr)
            base,spec=rendered(w,h,scene,index);target,before,after,mask,expected,reason,harmful=make_case(base,spec,dpr,category,index,rng)
            validate(target,before,after,mask,category,harmful)
            id=hashlib.sha256(f'stress-v1-{rng.getrandbits(128)}'.encode()).hexdigest()[:14];folder=root/id;folder.mkdir(exist_ok=True)
            for name,img in [('target',target),('before',before),('after',after),('mask',mask)]:
                if img is not None:img.save(folder/f'{name}.png',compress_level=3)
            prefix=f'fixtures/stress-holdout/{id}/';rec={'id':id,'target':prefix+'target.png','before':prefix+'before.png','after':prefix+'after.png','width':w,'height':h,'css_width':css[0],'css_height':css[1],'dpr':dpr,'expected':expected,'category':category,'reason':reason,'harmful_regions':harmful,'before_vs_target_bounds':exact_bounds(before,target),'after_vs_target_bounds':exact_bounds(after,target)}
            if harmful:rec.update(harm_bounds=harmful[0]['bounds'],harm_region=harmful[0]['region'])
            if mask is not None:rec['mask']=prefix+'mask.png'
            cases.append(rec)
    rng.shuffle(cases)
    manifest={'schema_version':1,'split':'stress-holdout','paths_relative_to':'.','bounds_convention':'[x0,y0,x1,y1), pixel coordinates; x1 and y1 are exclusive','mask_convention':'white = comparison included; black = comparison excluded','expected_labels':{'PASS':'benign intended edit','REJECT':'deliberate harmful edit','NEUTRAL':'repeat or benign incidental capture variation'},'generation':'Original multiscale procedural textures, anti-aliased vector overlays and known localized or diffuse edits; no visual comparison engine was used.','cases':cases}
    (HERE/'stress_holdout_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(len(cases),{label:sum(x['expected']==label for x in cases) for label in ['PASS','REJECT','NEUTRAL']})


if __name__=='__main__':main()
