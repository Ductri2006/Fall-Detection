"""Preregistered v3 search for event-balanced and phase-regularized causal GRUs."""
from __future__ import annotations

import argparse, copy, json, math, os, random, sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

os.environ["PROCESSOR_ARCHITECTURE"] = "AMD64"
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from safer_temporal_training import sha256, transform, write_json
from safer_temporal_v2 import OUTPUT as V2, EVALUATION_SUBJECTS, fit_array_scaler, infer_raw, public_metrics, read
from temporal_alert_policy import run_policy

OUTPUT = Path(os.environ.get("SAFER_V3_OUTPUT", str(ROOT / "model_data/safer_v3")))
V1 = Path(os.environ.get("SAFER_V1_OUTPUT", str(ROOT / "model_data/safer_v1")))
ALERT_V1 = ROOT / "outputs/safer_alert_policy_v1_20260915"
PHASES = ["background", "pre_fall", "falling", "post_fall", "unknown"]
RECIPES = [
    {"id": "event_balanced", "hard_share": 0.00, "aux_weight": 0.00},
    {"id": "hard05", "hard_share": 0.05, "aux_weight": 0.00},
    {"id": "hard10", "hard_share": 0.10, "aux_weight": 0.00},
    {"id": "hard15", "hard_share": 0.15, "aux_weight": 0.00},
    {"id": "hard05_phase10", "hard_share": 0.05, "aux_weight": 0.10},
    {"id": "hard05_phase20", "hard_share": 0.05, "aux_weight": 0.20},
]
IMMEDIATE_GRID = [0.90, 0.925, 0.95, 0.975, 0.99, 0.995, 1.1]
SUSTAINED_GRID = [0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9]
FIXED = {"consecutive_windows": 2, "max_gap_ms": 750.0, "cooldown_ms": 5000.0}


class MultiTaskGRU(nn.Module):
    def __init__(self, hidden_size=32):
        super().__init__()
        self.rnn = nn.GRU(64, hidden_size, batch_first=True)
        self.norm = nn.LayerNorm(hidden_size)
        self.fall_head = nn.Linear(hidden_size, 1)
        self.phase_head = nn.Linear(hidden_size, len(PHASES))

    def forward(self, values):
        _, hidden = self.rnn(values)
        features = self.norm(hidden[-1])
        return self.fall_head(features).squeeze(-1), self.phase_head(features)


def infer(model, x, device, batch=2048):
    model.eval(); scores=[]
    with torch.no_grad():
        for part in torch.from_numpy(x).split(batch):
            logits, _ = model(part.to(device)); scores.append(torch.sigmoid(logits).cpu().numpy())
    return np.concatenate(scores)


def timeline_targets(metadata):
    cache={}; phases=[]; events=[]; actions=[]
    for row in metadata:
        session=row["session_key"]
        if session not in cache: cache[session]=read(Path(session))
        timeline=cache[session]; end=float(row["end_ms"])
        intervals=[x for x in timeline.get("intervals",[]) if float(x["start_ms"])<=end<float(x["end_ms"])]
        phases.append(intervals[0]["phase"] if intervals and intervals[0]["phase"] in PHASES else "unknown")
        actions.append(intervals[0]["action"] if intervals else "unknown")
        matched=[x["event_id"] for x in timeline.get("events",[]) if float(row["start_ms"])<=float(x["onset_ms"])<=float(row["end_ms"])]
        events.append(matched[0] if matched else None)
    return np.array([PHASES.index(x) for x in phases],np.int64), actions, events


def recipe_weights(labels, metadata, hard, actions, events, hard_share):
    labels=np.asarray(labels); hard=np.asarray(hard,bool); weights=np.zeros(len(labels),np.float64)
    positive=np.flatnonzero(labels==1); negative=np.flatnonzero(labels==0)
    positive_groups=[f"{row['source_sha256']}|{event}" for row,event in zip(metadata,events)]
    negative_groups=[f"{row['source_sha256']}|{action}" for row,action in zip(metadata,actions)]
    def distribute(indices,total,groups):
        unique=sorted({groups[i] for i in indices})
        for group in unique:
            members=np.array([i for i in indices if groups[i]==group])
            weights[members]+=total/len(unique)/len(members)
    if any(events[i] is None for i in positive): raise ValueError("Positive window lacks event")
    distribute(positive,.5,positive_groups)
    distribute(negative,.5*(1-hard_share),negative_groups)
    if hard_share:
        hard_indices=np.flatnonzero(hard)
        distribute(hard_indices,.5*hard_share,negative_groups)
    weights*=len(labels)/weights.sum()
    if abs(weights[positive].sum()/weights.sum()-.5)>1e-6: raise ValueError("Class mass drift")
    return weights.astype(np.float32)


def best_policy(rows):
    candidates=[]
    for immediate in IMMEDIATE_GRID:
        for sustained in SUSTAINED_GRID:
            if immediate<=sustained: continue
            policy={"immediate_threshold":immediate,"sustained_threshold":sustained,**FIXED}
            metrics=public_metrics(run_policy(rows,policy))
            if metrics["event_recall"]>=40/43 and metrics["view_event_recall"]>=104/127:
                candidates.append({"policy":policy,"metrics":metrics})
    if not candidates:return None
    return min(candidates,key=lambda x:(x["metrics"]["false_alerts_per_hour"],-x["metrics"]["view_event_recall"],-x["metrics"]["event_recall"],x["policy"]["immediate_threshold"],x["policy"]["sustained_threshold"]))


def prepare(output=OUTPUT):
    if output.exists(): raise ValueError("V3 search output exists")
    output.mkdir(parents=True)
    v2prep=read(V2/"prepared.json")
    sources=[V2/"train.npz",V2/"train_index.json",V2/"calibration.npz",V2/"calibration_index.json",V2/"evaluation.npz",V2/"evaluation_index.json",V2/"prepared.json",V2/"protocol.json"]
    train_meta=read(V2/"train_index.json"); train=np.load(V2/"train.npz")
    phase,actions,events=timeline_targets(train_meta)
    np.savez_compressed(output/"train_auxiliary.npz",phase=phase)
    write_json(output/"train_groups.json",{"actions":actions,"events":events})
    design={
        "schema":"temporal_safer_v3_search_protocol","created_utc":datetime.now(timezone.utc).isoformat(),
        "status":"frozen_before_search","recipes":RECIPES,"max_epochs":20,"seed":20260915,
        "batch_size":256,"learning_rate":.001,"weight_decay":.01,"gradient_clip":1.0,
        "architecture":"unidirectional GRU32 with fall head and optional five-phase auxiliary head",
        "positive_weighting":"equal mass per camera-event pair","negative_weighting":"equal base mass per camera-action group plus recipe hard bonus",
        "checkpoint_and_recipe_selection":"min calibration false alerts/hour subject to >=40/43 events and >=104/127 camera-events; ties by coverage then BCE",
        "policy_grid":{"immediate_threshold":IMMEDIATE_GRID,"sustained_threshold":SUSTAINED_GRID,**FIXED},
        "source_hashes":{str(p):sha256(p) for p in sources},"code_sha256":sha256(Path(__file__)),
        "train_auxiliary_sha256":sha256(output/"train_auxiliary.npz"),"train_groups_sha256":sha256(output/"train_groups.json"),
        "evaluation_access_policy":"search action must not open evaluation arrays or predictions",
        "locked_test_processed":False,"locked_test_evaluated":False,
        "limitations":["Existing development evaluation was exposed by v1/v2 and is not an untouched test.","Architecture search can overfit four calibration subjects.","No new continuous ADL is included."],
    }
    write_json(output/"protocol.json",design)
    return design


def search(output=OUTPUT):
    protocol=read(output/"protocol.json")
    if (output/"search_results.json").exists():raise ValueError("Search complete")
    if protocol["code_sha256"]!=sha256(Path(__file__)) or protocol["locked_test_evaluated"]:raise ValueError("Protocol drift")
    for path,digest in protocol["source_hashes"].items():
        if sha256(Path(path))!=digest:raise ValueError(f"Source drift {path}")
    train=dict(np.load(V2/"train.npz")); train_meta=read(V2/"train_index.json")
    cal=dict(np.load(V2/"calibration.npz")); cal_meta=read(V2/"calibration_index.json")
    aux=np.load(output/"train_auxiliary.npz")["phase"]; groups=read(output/"train_groups.json")
    mean,scale=fit_array_scaler(train["x"],train["mask"]); np.savez(output/"scaler.npz",mean=mean,scale=scale)
    x=transform(train["x"],train["mask"],mean,scale); cx=transform(cal["x"],cal["mask"],mean,scale)
    device=torch.device("cuda" if torch.cuda.is_available() else "cpu"); outcomes=[]
    for recipe in RECIPES:
        folder=output/recipe["id"];folder.mkdir()
        weights=recipe_weights(train["y"],train_meta,train["hard_negative"],groups["actions"],groups["events"],recipe["hard_share"])
        random.seed(protocol["seed"]);np.random.seed(protocol["seed"]);torch.manual_seed(protocol["seed"]);torch.use_deterministic_algorithms(True)
        if device.type=="cuda":torch.cuda.manual_seed_all(protocol["seed"])
        loader=DataLoader(TensorDataset(torch.from_numpy(x),torch.from_numpy(train["y"].astype(np.float32)),torch.from_numpy(aux),torch.from_numpy(weights)),batch_size=protocol["batch_size"],shuffle=True,generator=torch.Generator().manual_seed(protocol["seed"]))
        model=MultiTaskGRU().to(device);optim=torch.optim.AdamW(model.parameters(),lr=protocol["learning_rate"],weight_decay=protocol["weight_decay"])
        history=[];best=None;best_state=None;best_scores=None
        for epoch in range(1,protocol["max_epochs"]+1):
            model.train();loss_total=0.;count=0
            for xb,yb,pb,wb in loader:
                xb,yb,pb,wb=xb.to(device),yb.to(device),pb.to(device),wb.to(device);optim.zero_grad()
                fall_logits,phase_logits=model(xb)
                fall_loss=nn.functional.binary_cross_entropy_with_logits(fall_logits,yb,reduction="none")
                phase_loss=nn.functional.cross_entropy(phase_logits,pb,reduction="none")
                loss=((fall_loss+recipe["aux_weight"]*phase_loss)*wb).mean();loss.backward();nn.utils.clip_grad_norm_(model.parameters(),protocol["gradient_clip"]);optim.step()
                loss_total+=float(loss.detach())*len(xb);count+=len(xb)
            scores=infer(model,cx,device);labels=cal["y"].astype(np.float32)
            bce=float(nn.functional.binary_cross_entropy(torch.from_numpy(scores).clamp(1e-7,1-1e-7),torch.from_numpy(labels)))
            rows=[{**r,"score":float(s)} for r,s in zip(cal_meta,scores)];choice=best_policy(rows)
            record={"epoch":epoch,"train_loss":loss_total/count,"calibration_bce":bce,"eligible":choice is not None,"policy":choice["policy"] if choice else None,"operational":choice["metrics"] if choice else None}
            history.append(record);print(json.dumps({"recipe":recipe["id"],**record}),flush=True)
            if choice:
                key=(choice["metrics"]["false_alerts_per_hour"],-choice["metrics"]["view_event_recall"],-choice["metrics"]["event_recall"],bce,epoch)
                if best is None or key<best:
                    best=key;best_state=copy.deepcopy(model.state_dict());best_scores=scores.copy();best_record=record
        write_json(folder/"history.json",history)
        if best_state is None:
            outcomes.append({"recipe":recipe,"eligible":False});continue
        torch.save({"state_dict":{k:v.cpu() for k,v in best_state.items()},"mean":torch.from_numpy(mean),"scale":torch.from_numpy(scale),"recipe":recipe,"selected_epoch":best_record["epoch"],"development_only":True,"locked_test_evaluated":False},folder/"gru.pt")
        write_json(folder/"calibration_predictions.json",[{**r,"score":float(s)} for r,s in zip(cal_meta,best_scores)])
        outcome={"recipe":recipe,"eligible":True,"selected_epoch":best_record["epoch"],"calibration_bce":best_record["calibration_bce"],"policy":best_record["policy"],"calibration":best_record["operational"],"checkpoint_sha256":sha256(folder/"gru.pt")};outcomes.append(outcome);write_json(folder/"result.json",outcome)
    eligible=[x for x in outcomes if x["eligible"]]
    chosen=min(eligible,key=lambda x:(x["calibration"]["false_alerts_per_hour"],-x["calibration"]["view_event_recall"],-x["calibration"]["event_recall"],x["calibration_bce"],x["recipe"]["id"]))
    selected={"schema":"temporal_safer_v3_selected","created_utc":datetime.now(timezone.utc).isoformat(),"status":"frozen_before_evaluation","choice":chosen,"evaluation_opened":False,"locked_test_evaluated":False}
    write_json(output/"selected.json",selected);write_json(output/"search_results.json",{"outcomes":outcomes,"selected_recipe":chosen["recipe"]["id"],"evaluation_opened":False,"locked_test_evaluated":False})
    return selected


def evaluate(output=OUTPUT):
    if (output/"final_results.json").exists():raise ValueError("Evaluation complete")
    selected=read(output/"selected.json");choice=selected["choice"];folder=output/choice["recipe"]["id"]
    checkpoint=torch.load(folder/"gru.pt",map_location="cpu",weights_only=True);data=dict(np.load(V2/"evaluation.npz"));meta=read(V2/"evaluation_index.json")
    mean,scale=checkpoint["mean"].numpy(),checkpoint["scale"].numpy();x=transform(data["x"],data["mask"],mean,scale)
    model=MultiTaskGRU();model.load_state_dict(checkpoint["state_dict"]);scores=infer(model,x,torch.device("cpu"))
    rows=[{**r,"score":float(s)} for r,s in zip(meta,scores)];v3=public_metrics(run_policy(rows,choice["policy"]))
    v1rows=[r for r in read(V1/"validation_predictions.json") if r["subject_namespace"] in EVALUATION_SUBJECTS];v1policy=read(ALERT_V1/"selected_policy.json")["selected_policy"];v1=public_metrics(run_policy(v1rows,v1policy))
    v2=read(V2/"final_results.json")["v2"]
    promote=v3["event_recall"]>=v1["event_recall"] and v3["view_event_recall"]>=v1["view_event_recall"] and v3["false_alerts_per_hour"]<=v1["false_alerts_per_hour"]
    result={"schema":"temporal_safer_v3_final","created_utc":datetime.now(timezone.utc).isoformat(),"status":"complete_development_only","selected":choice,"v1":v1,"v2":v2,"v3":v3,"promotion_gate_passed":promote,"recommendation":"promote_v3_candidate_for_locked_test" if promote else "keep_v1","evaluation_was_previously_exposed":True,"locked_test_evaluated":False}
    write_json(output/"evaluation_predictions.json",rows);write_json(output/"final_results.json",result);return result


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("action",choices=("prepare","search","evaluate"));parser.add_argument("--output",type=Path,default=OUTPUT);args=parser.parse_args()
    print(json.dumps({"prepare":prepare,"search":search,"evaluate":evaluate}[args.action](args.output.resolve()),ensure_ascii=False,indent=2))
