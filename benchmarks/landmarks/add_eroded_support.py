#!/usr/bin/env python3
"""Independent conservative 3×3 candidate-mask support, in reference coordinates."""
from pathlib import Path
import json
import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent


def box(a):
    y,x=np.nonzero(a)
    return None if not len(x) else [int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)]


def produce():
    for split in ('dev','holdout'):
        path=HERE/f'{split}_manifest.json';manifest=json.loads(path.read_text())
        manifest['eroded_mask_convention']='expected_eroded_overlap_mask samples a 3×3 neighborhood around the nearest inverse-mapped source center and requires every neighbor included and in candidate bounds, with default all-white candidate mask. expected_eroded_mask_only_overlap_mask uses that erosion only when candidate_mask was supplied; otherwise it equals expected_overlap_mask. Both intersect reference mask.'
        for r in manifest['cases']:
            cw,ch=r['candidate_width'],r['candidate_height'];rw,rh=r['reference_width'],r['reference_height'];m=np.array(r['generating_affine_matrix']).reshape(2,3)
            xx,yy=np.meshgrid(np.arange(rw),np.arange(rh));ref=np.stack([xx,yy],axis=-1)-m[:,2];src=ref@np.linalg.inv(m[:,:2]).T
            x,y=src[:,:,0],src[:,:,1];cx=np.floor(x+.5).astype(int);cy=np.floor(y+.5).astype(int)
            geom=(x>=0)&(x<=cw-1)&(y>=0)&(y<=ch-1);accept=geom.copy()
            cm=np.asarray(Image.open(HERE/r['candidate_mask']))>0 if 'candidate_mask' in r else np.ones((ch,cw),bool)
            rm=np.asarray(Image.open(HERE/r['mask']))>0 if 'mask' in r else np.ones((rh,rw),bool)
            for i in (-1,0,1):
                for j in (-1,0,1):
                    px=cx+i;py=cy+j;accept&=(px>=0)&(px<cw)&(py>=0)&(py<ch)&cm[np.clip(py,0,ch-1),np.clip(px,0,cw-1)]
            accept&=rm
            legacy=np.asarray(Image.open(HERE/r['expected_overlap_mask']))>0;assert np.all(~accept|legacy)
            folder=(HERE/r['reference']).parent
            for key,valid in [('expected_eroded_overlap_mask',accept),('expected_eroded_mask_only_overlap_mask',accept if 'candidate_mask' in r else legacy)]:
                fn=folder/(key+'.png');Image.fromarray(np.uint8(valid)*255).save(fn,compress_level=4);r[key]=str(fn.relative_to(HERE));r[key+'_bounds']=box(valid);r[key+'_pixels']=int(valid.sum())
        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(manifest,indent=2)+'\n');tmp.replace(path)


if __name__=='__main__':produce()
