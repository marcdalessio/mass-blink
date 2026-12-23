"""Independent checks of manually supplied similarity correspondences and raster application."""
import argparse
import json
from pathlib import Path
import statistics
import time

import numpy as np
from PIL import Image

from mass_blink.engine import load_image
from mass_blink.landmarks import register_landmarks


def mask(path, size):
    if path is None:
        return np.ones((size[1],size[0]),dtype=bool)
    with Image.open(path) as image:
        return np.asarray(image.convert('L'))>=128


def evaluate_warp(out, report, reference, candidate, ref_valid, cand_valid):
    links=report['artifacts']
    if not ('aligned' in links and 'overlap' in links):
        return None
    aligned=np.asarray(load_image(out/links['aligned']),dtype=np.float64)
    with Image.open(out/links['overlap']) as image:
        overlap=np.asarray(image.convert('L'))
    transform=np.asarray(report['fit']['matrix'],dtype=np.float64)
    linear=transform[:,:2]; translate=transform[:,2]
    inverse=np.linalg.inv(linear)
    width,height=reference.size; sw,sh=candidate.size
    source=np.asarray(candidate,dtype=np.float64)
    mask_mismatch=0; invalid_mask_values=int(((overlap!=0)&(overlap!=255)).sum()); rgb_max=0.0; pixels=0
    for top in range(0,height,128):
        bottom=min(height,top+128)
        yy,xx=np.mgrid[top:bottom,0:width]
        dest=np.stack((xx,yy),axis=-1).astype(np.float64)
        origin=(dest-translate)@inverse.T
        u,v=origin[...,0],origin[...,1]
        nx,ny=np.floor(u+.5).astype(np.int64),np.floor(v+.5).astype(np.int64)
        valid=(nx>=1)&(nx<sw-1)&(ny>=1)&(ny<sh-1)&ref_valid[top:bottom]
        xclip=np.clip(nx,1,max(1,sw-2));yclip=np.clip(ny,1,max(1,sh-2))
        if sw<3 or sh<3:
            valid[:]=False
        else:
            for dy in (-1,0,1):
                for dx in (-1,0,1):
                    valid &= cand_valid[yclip+dy,xclip+dx]
        mask_mismatch += int(np.logical_xor(valid,overlap[top:bottom]==255).sum())
        if valid.any():
            sx=np.floor(u[valid]).astype(int);sy=np.floor(v[valid]).astype(int)
            fx=(u[valid]-sx)[:,None];fy=(v[valid]-sy)[:,None]
            # Nearest may fall at source edges only on the excluded halo.
            expected=((1-fx)*(1-fy)*source[sy,sx]+fx*(1-fy)*source[sy,sx+1]
                      +(1-fx)*fy*source[sy+1,sx]+fx*fy*source[sy+1,sx+1])
            rgb_max=max(rgb_max,float(np.abs(expected-aligned[top:bottom][valid]).max()))
            pixels+=int(valid.sum())
    return {'mask_exact':mask_mismatch==0 and invalid_mask_values==0,'mask_mismatch_pixels':mask_mismatch,
            'invalid_mask_values':invalid_mask_values,'included_pixels':pixels,'max_abs_rgb_error_vs_bilinear':rgb_max,
            'rgb_within_one_level':rgb_max<=1.00001}


def matrix_error(case, estimate, candidate):
    known=case.get('matrix',case.get('ground_truth_matrix'))
    if known is None or estimate is None:
        return None
    gt=np.asarray(known,dtype=np.float64).reshape(2,3)
    fit=np.asarray(estimate,dtype=np.float64).reshape(2,3)
    w,h=candidate.size
    probes=np.array([[0,0,1],[w-1,0,1],[0,h-1,1],[w-1,h-1,1],[(w-1)/2,(h-1)/2,1]],dtype=float)
    return float(np.linalg.norm(probes@(fit-gt).T,axis=1).max())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--artifacts',type=Path,required=True)
    args=parser.parse_args(); manifest=json.loads(args.manifest.read_text()); base=args.manifest.parent
    records=[]
    for i,case in enumerate(manifest['cases']):
        def path(key):return base/case[key] if case.get(key) else None
        target=path('reference') or path('target'); candidate_path=path('candidate'); points=path('points') or path('landmarks')
        ref_mask=path('reference_mask') or path('mask'); cand_mask=path('candidate_mask')
        output=args.artifacts/case['id'];start=time.perf_counter()
        try:
            report=register_landmarks(target,candidate_path,output,points=points,reference_mask=ref_mask,candidate_mask=cand_mask)
        except (ValueError,OSError) as exc:
            record={'id':case['id'],'expected':case['expected'],'category':case['category'],'accepted':False,
                    'status':'error','reasons':[str(exc)],'seconds':time.perf_counter()-start}
        else:
            elapsed=time.perf_counter()-start
            ref=load_image(target);cand=load_image(candidate_path)
            rv,cv=mask(ref_mask,ref.size),mask(cand_mask,cand.size)
            fit=report.get('fit') or {}
            estimate=fit.get('matrix')
            error=matrix_error(case,estimate,cand) if case['expected']=='ACCEPT' else None
            verification=evaluate_warp(output,report,ref,cand,rv,cv) if report['accepted'] else None
            replay=None
            if report['accepted']:
                modified=np.array(cand);h,w=modified.shape[:2];modified[h//2:h//2+3,w//2:w//2+3]=255-modified[h//2:h//2+3,w//2:w//2+3]
                modified_path=output/'modified.png';Image.fromarray(modified).save(modified_path)
                applied=register_landmarks(target,modified_path,output/'replay',apply_transform=output/report['artifacts']['report'],reference_mask=ref_mask,candidate_mask=cand_mask)
                replay_verify=evaluate_warp(output/'replay',applied,ref,load_image(modified_path),rv,cv)
                replay=bool(applied['status']=='applied' and applied['fit']['matrix']==estimate and replay_verify and replay_verify['mask_exact'] and replay_verify['rgb_within_one_level'])
            record={'id':case['id'],'expected':case['expected'],'category':case['category'],'accepted':report['accepted'],
                    'status':report['status'],'reasons':report['reasons'],'seconds':elapsed,
                    'ground_truth_matrix':case.get('matrix',case.get('ground_truth_matrix')),'fit_matrix':estimate,
                    'maximum_corner_error_px':error,'warp_check':verification,'fixed_transform_replay_exact':replay}
        records.append(record)
        print(f"{i+1}/{len(manifest['cases'])} {case['expected']} {case['category']} -> {record['status']}; error={record.get('maximum_corner_error_px')}",flush=True)
    valid=[r for r in records if r['expected']=='ACCEPT'];unsafe=[r for r in records if r['expected']!='ACCEPT'];accepted=[r for r in records if r['accepted']];correct=[r for r in valid if r['accepted']]
    summary={'valid_cases':len(valid),'valid_accepted':len(correct),'accepted_within_1px':sum(r['maximum_corner_error_px'] is not None and r['maximum_corner_error_px']<=1.00001 for r in correct),
             'unsafe_cases':len(unsafe),'unsafe_accepted':sum(r['accepted'] for r in unsafe),'all_accepted':len(accepted),
             'exact_masks':sum(r['warp_check'] and r['warp_check']['mask_exact'] for r in accepted),
             'rgb_within_1_level':sum(r['warp_check'] and r['warp_check']['rgb_within_one_level'] for r in accepted),
             'exact_replays':sum(r['fixed_transform_replay_exact'] is True for r in accepted),
             'median_seconds':statistics.median(r['seconds'] for r in records)}
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps({'split':manifest['split'],'summary':summary,'rows':records},indent=2,allow_nan=False)+'\n')
    print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
