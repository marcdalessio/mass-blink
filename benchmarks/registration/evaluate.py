"""Evaluate integer translation registration on independently generated image pairs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import statistics
import time

import numpy as np
from PIL import Image

from mass_blink.engine import load_image
from mass_blink.registration import register


def mask_pixels(path, size):
    if path is None:
        return np.ones((size[1],size[0]),dtype=bool)
    with Image.open(path) as image:
        return np.asarray(image.convert('L'))>=128


def check_artifacts(directory, report, reference, candidate, reference_mask, candidate_mask):
    dx,dy=report['offset']['dx'],report['offset']['dy']
    w,h=reference.size
    l,t,r,b=max(0,dx),max(0,dy),min(w,w+dx),min(h,h+dy)
    expected=np.zeros((h,w),dtype=bool)
    expected[t:b,l:r]=reference_mask[t:b,l:r] & candidate_mask[t-dy:b-dy,l-dx:r-dx]
    pixels=np.asarray(candidate)
    expected_pixels=pixels[t-dy:b-dy,l-dx:r-dx]
    root=report['artifacts']
    alignment=root.get('aligned') or root.get('proposed')
    overlap=root.get('overlap') or root.get('proposed_overlap')
    if not alignment or not overlap:
        return {'valid':False,'error':'missing artifact links'}
    result=load_image(directory/alignment)
    with Image.open(directory/overlap) as mask:
        actual=np.asarray(mask.convert('L'))
    local=expected[t:b,l:r]
    return {
        'valid':bool(result.size==(w,h) and actual.shape==expected.shape
                     and np.array_equal(actual,expected.astype(np.uint8)*255)
                     and np.array_equal(np.asarray(result)[t:b,l:r][local],expected_pixels[local])),
        'overlap_pixels':int(expected.sum()),
        'overlap_mask_exact':bool(actual.shape==expected.shape and np.array_equal(actual,expected.astype(np.uint8)*255)),
        'included_pixel_values_exact':bool(np.array_equal(np.asarray(result)[t:b,l:r][local],expected_pixels[local])),
    }


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--artifacts',type=Path,required=True)
    args=parser.parse_args()
    manifest=json.loads(args.manifest.read_text())
    base=args.manifest.parent
    records=[]
    for i,case in enumerate(manifest['cases']):
        target=base/case['target']; candidate=base/case['candidate']
        ref_mask=base/(case.get('reference_mask') or case.get('mask')) if case.get('reference_mask') or case.get('mask') else None
        cand_mask=base/case['candidate_mask'] if case.get('candidate_mask') else None
        directory=args.artifacts/case['id']
        start=time.perf_counter()
        report=register(target,candidate,directory,max_shift=manifest['max_shift'],reference_mask=ref_mask,candidate_mask=cand_mask)
        seconds=time.perf_counter()-start
        offset=report.get('offset')
        error=(max(abs(offset['dx']-case['dx']),abs(offset['dy']-case['dy']))
               if offset is not None and case['expected']=='SUCCESS' else None)
        reference=load_image(target); image=load_image(candidate)
        ref_valid=mask_pixels(ref_mask,reference.size); cand_valid=mask_pixels(cand_mask,reference.size)
        artifacts=(check_artifacts(directory,report,reference,image,ref_valid,cand_valid) if offset and report.get('artifacts') else None)
        replay=None
        if report['accepted']:
            # Simulate a later candidate edit at fixed coordinates. Applying the
            # saved transform must preserve the offset and new pixel bytes.
            changed=np.array(image)
            h,w=changed.shape[:2]; changed[h//2:h//2+3,w//2:w//2+3]=255-changed[h//2:h//2+3,w//2:w//2+3]
            changed_path=directory/'edited.png'; Image.fromarray(changed).save(changed_path)
            repeat=register(target,changed_path,directory/'replay',reference_mask=ref_mask,candidate_mask=cand_mask,
                            apply_transform=directory/'registration.json')
            verify=check_artifacts(directory/'replay',repeat,reference,load_image(changed_path),ref_valid,cand_valid)
            replay=repeat['status']=='applied' and repeat['offset']==offset and verify['valid']
        record={'id':case['id'],'expected':case['expected'],'category':case['category'],
                'size_px':[case['width'],case['height']],'ground_truth_offset':[case['dx'],case['dy']],
                'estimated_offset':offset,'offset_error_linf_px':error,'accepted':report['accepted'],
                'status':report['status'],'reasons':report['reasons'],'score':report.get('score'),
                'identity_score':report.get('identity_score'),'runner_up_score':report.get('runner_up_score'),
                'margin':report.get('margin'),'confidence':report.get('confidence'),'seconds':seconds,
                'artifact_check':artifacts,'fixed_transform_replay_exact':replay}
        records.append(record)
        print(f"{i+1}/{len(manifest['cases'])} {case['expected']} {case['category']} -> {report['status']} {offset}, error={error}",flush=True)
    success=[r for r in records if r['expected']=='SUCCESS']
    accepted_correct=[r for r in success if r['accepted'] and r['offset_error_linf_px']<=1]
    accepted=[r for r in success if r['accepted']]
    unsafe=[r for r in records if r['expected']!='SUCCESS']
    yes=[r for r in records if r['accepted']]
    timings=sorted(r['seconds'] for r in records)
    summary={'expected_unique_translations':len(success),'accepted_unique_translations':len(accepted),
             'accepted_within_1px':len(accepted_correct),'accepted_exact':sum(r['offset_error_linf_px']==0 for r in accepted),
             'unsafe_cases':len(unsafe),'unsafe_accepted':sum(r['accepted'] for r in unsafe),
             'ambiguous_cases':sum(r['expected']=='AMBIGUOUS' for r in unsafe),
             'ambiguous_accepted':sum(r['expected']=='AMBIGUOUS' and r['accepted'] for r in unsafe),
             'accepted_artifacts_exact':sum(bool(r['artifact_check'] and r['artifact_check']['valid']) for r in yes),
             'accepted_count':len(yes),'exact_fixed_transform_replays':sum(r['fixed_transform_replay_exact'] is True for r in yes),
             'median_seconds':statistics.median(timings),'p95_seconds':float(np.percentile(timings,95)),
             'status_counts':dict(Counter(r['status'] for r in records))}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps({'split':manifest['split'],'max_shift':manifest['max_shift'],'summary':summary,'rows':records},indent=2,allow_nan=False)+'\n')
    print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
