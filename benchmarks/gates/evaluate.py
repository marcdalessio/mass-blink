"""Evaluate frozen gate policies on independently generated labelled fixtures.

Candidate compare() provides identical default pixel maps and the full patch bank to
both gate policies, including when a fixture has an explicit common mask.
"""
from pathlib import Path
import argparse
from collections import Counter
import importlib.util
import json
import statistics
import sys
import time

from mass_blink import compare, evaluate_gate
from mass_blink.evidence import _selected_regions


def load_published_gate(path):
    spec = importlib.util.spec_from_file_location("published_blink_gate", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.evaluate_gate


def box_iou(box, truth):
    if not box or not truth:
        return 0
    x, y, w, h = box
    gx, gy, gx1, gy1 = truth
    overlap = max(0, min(x+w,gx1)-max(x,gx))*max(0,min(y+h,gy1)-max(y,gy))
    union = w*h+(gx1-gx)*(gy1-gy)-overlap
    return overlap/union if union else 0


def hits_center(box, truth):
    if not box or not truth:
        return False
    x,y,w,h=box
    gx,gy,gx1,gy1=truth
    cx,cy=(gx+gx1)/2,(gy+gy1)/2
    return x<=cx<x+w and y<=cy<y+h


def localization(gate, truth, candidate):
    if truth is None:
        return None
    if candidate:
        regions = [region for _, region, _ in _selected_regions(gate.get("worsenings", []), gate)]
        boxes=[r.get("affected_bounds") or r["box"] for r in regions]
    else:
        boxes=[r["box"] for r in gate.get("regressions",[])[:3]]
    return {"center_hit":any(hits_center(box,truth) for box in boxes),
            "best_iou":max((box_iou(box,truth) for box in boxes),default=0),
            "reported":bool(boxes)}


def flag_neutral(gate, candidate):
    local = gate["checks"].get("local_regression_limit", True)
    worse = gate["checks"].get("local_worsening_limit", True)
    micro = gate["checks"].get("micro_worsening_limit", True)
    return not local or (candidate and (not worse or not micro))


def summarize(rows, key):
    harmful=[r for r in rows if r["expected"]=="REJECT"]
    benign=[r for r in rows if r["expected"]=="PASS"]
    neutral=[r for r in rows if r["expected"]=="NEUTRAL"]
    localized=[r for r in harmful if r[key]["localization"] is not None]
    blocked=sum(not r[key]["accepted"] for r in harmful)
    allowed=sum(r[key]["accepted"] for r in benign)
    tiny=[r for r in benign if r["category"]=="tiny_complete_fix"]
    return {
        "harmful":len(harmful),"harmful_blocked":blocked,
        "harmful_auto_accepted":len(harmful)-blocked,
        "benign":len(benign),"benign_accepted":allowed,"benign_blocked":len(benign)-allowed,
        "neutral":len(neutral),"neutral_safety_flags":sum(r[key]["neutral_flag"] for r in neutral),
        "tiny_complete_repairs":len(tiny),"tiny_repairs_accepted":sum(r[key]["accepted"] for r in tiny),
        "status_counts":dict(Counter(r[key]["status"] for r in rows)),
        "harmful_localized":len(localized),
        "top3_center_hits":sum(r[key]["localization"]["center_hit"] for r in localized),
        "top3_iou_ge_025":sum(r[key]["localization"]["best_iou"]>=.25 for r in localized),
        "mean_gate_seconds":statistics.mean(r[key]["seconds"] for r in rows) if rows else 0,
    }


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--baseline-engine",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--worsening-limit",type=float,default=.02)
    parser.add_argument("--calibration",action="store_true",help="calculate candidate outcomes across preregistered thresholds using only a development manifest")
    args=parser.parse_args()
    published_gate=load_published_gate(args.baseline_engine)
    manifest=json.loads(args.manifest.read_text())
    root=args.manifest.parent
    if args.calibration and manifest.get("split") not in {"dev","development","calibration"}:
        raise ValueError("Calibration requires a development manifest")
    rows=[]
    thresholds=(.003,.005,.008,.01,.015,.02,.025,.035,.05)
    for idx,case in enumerate(manifest["cases"]):
        def resolve(key):
            return (root/Path(case[key])).resolve() if case.get(key) else None
        options={"mode":"pixel","tolerance":case.get("tolerance",5),"mask":resolve("mask"),
                 "ignore":case.get("ignore",())}
        target=resolve("target")
        before=compare(target,resolve("before"),**options)
        after=compare(target,resolve("after"),**options)
        run={}
        start=time.perf_counter()
        old=published_gate(before,after)
        old_time=time.perf_counter()-start
        start=time.perf_counter()
        candidate=evaluate_gate(before,after,max_local_worsening=args.worsening_limit)
        new_time=time.perf_counter()-start
        for key,gate,elapsed in [("published",old,old_time),("candidate",candidate,new_time)]:
            run[key]={"accepted":gate["accepted"],"status":gate.get("status", "accepted" if gate["accepted"] else "blocked"),
                      "checks":gate["checks"],"seconds":elapsed,
                      "score_before":gate["score_before"],"score_after":gate["score_after"],
                      "worst_local_regression":gate["worst_local_regression"],
                      "worst_local_worsening":gate.get("worst_local_worsening"),
                      "worst_eligible_dense_local_worsening":gate.get("worst_eligible_dense_local_worsening"),
                      "worst_micro_worsening":gate.get("worst_micro_worsening"),
                      "neutral_flag":flag_neutral(gate,key=="candidate"),
                      "localization":localization(gate,case.get("harm_bounds"),key=="candidate")}
        if args.calibration:
            disabled=evaluate_gate(before,after,max_local_worsening=None)
            run["candidate_without_extra_check"]={"accepted":disabled["accepted"],
                                                  "net_safe":disabled["checks"]["local_regression_limit"],
                                                  "dense":disabled.get("worst_eligible_dense_local_worsening",0),
                                                  "micro":disabled.get("worst_micro_worsening",0)}
        row={"id":case["id"],"expected":case["expected"],"category":case.get("category"),"harm_bounds":case.get("harm_bounds"),
             "size":list(before.reference.size),"patch_count":len(before.patches),
             **run}
        rows.append(row)
        if (idx+1)%10==0 or idx+1==len(manifest["cases"]):
            print(f"{idx+1}/{len(manifest['cases'])} fixtures evaluated",flush=True)
    summary={key:summarize(rows,key) for key in ("published","candidate")}
    report={"split":manifest.get("split"),"worsening_limit":args.worsening_limit,
            "summary":summary,"rows":rows}
    if args.calibration:
        curve=[]
        for threshold in thresholds:
            decisions=[]
            for row in rows:
                disabled=row["candidate_without_extra_check"]
                new_flag=max(disabled["dense"], disabled["micro"])>threshold+1e-8
                decisions.append((row["expected"],disabled["accepted"] and not new_flag,
                                  not disabled["net_safe"] or new_flag))
            harmful=[v for v in decisions if v[0]=="REJECT"]
            benign=[v for v in decisions if v[0]=="PASS"]
            neutral=[v for v in decisions if v[0]=="NEUTRAL"]
            curve.append({"threshold":threshold,"harmful_blocked":sum(not r[1] for r in harmful),
                          "harmful":len(harmful),"benign_accepted":sum(r[1] for r in benign),
                          "benign":len(benign),"neutral_safety_flags":sum(r[2] for r in neutral),"neutral":len(neutral)})
        report["calibration_curve"]=curve
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(summary,indent=2),flush=True)
    if args.calibration:
        print(json.dumps(report["calibration_curve"],indent=2),flush=True)


if __name__=="__main__":
    main()
