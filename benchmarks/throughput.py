"""Measure compare-only throughput on the original four-view local website trial."""
import argparse
import importlib.util
import json
from pathlib import Path
import statistics
import sys
import time

from mass_blink import compare, evaluate_gate


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--count',type=int,default=100);args=p.parse_args()
    spec=importlib.util.spec_from_file_location('published_engine',args.baseline);old=importlib.util.module_from_spec(spec);sys.modules[spec.name]=old;spec.loader.exec_module(old)
    files=[f for f in sorted((args.root/'target').glob('*.png')) if (args.root/'before'/f.name).exists()]
    result={'comparison_count_per_engine':args.count,'views':len(files),'timing_scope':'image decoding, pixel residuals, patch scores and ranked regions; no artifact writes','engines':{}}
    for key,engine in [('published_0_1',old.compare),('current_0_2',compare)]:
        for f in files:engine(f,args.root/'before'/f.name)
        seconds=[];patches=0
        for i in range(args.count):
            f=files[i%len(files)];t=time.perf_counter();r=engine(f,args.root/'before'/f.name);seconds.append(time.perf_counter()-t);patches+=len(r.patches)
        result['engines'][key]={'comparisons':len(seconds),'patches':patches,'total_seconds':sum(seconds),'median_seconds':statistics.median(seconds),'patches_per_second':patches/sum(seconds),'comparisons_per_second':len(seconds)/sum(seconds)}
    pairs=[(compare(f,args.root/'before'/f.name),compare(f,args.root/'after'/f.name)) for f in files]
    times=[]
    for i in range(args.count):
        b,a=pairs[i%len(pairs)];t=time.perf_counter();evaluate_gate(b,a);times.append(time.perf_counter()-t)
    result['current_gate_only']={'count':len(times),'median_seconds':statistics.median(times),'total_seconds':sum(times),'timing_scope':'precomputed before/after comparisons; no file decoding, artifacts or agent inference'}
    args.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
