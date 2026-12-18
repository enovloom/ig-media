#!/usr/bin/env python3
"""Enrich fetched metrics; never infer DM counts or fabricate checkpoint snapshots."""
import argparse,json
from pathlib import Path
from collections import defaultdict

def ratio(n,d):return n/d if isinstance(n,(int,float)) and isinstance(d,(int,float)) and d>0 else None

def compare(a,b):
 if a is None or b is None:return '未判定（未取得またはreach=0）'
 if a==b==0:return '引き分け（双方0、母数も確認）'
 if min(a,b)==0:return '差あり（小標本・0件側あり、結論保留）'
 return '引き分け（1.2倍未満）' if max(a,b)/min(a,b)<1.2 else '差あり（母数・配信条件を確認して結論保留）'

def review(rows,repo):
 enriched=[];pairs=defaultdict(list)
 for r in rows:
  if r.get('age_h',0)<24:continue
  q=repo/'auto/queue'/r.get('queue_id','')/'post.json'
  p=json.loads(q.read_text()) if q.is_file() else {};b=p.get('brain',{})
  x={**r,**{k:p.get(k,b.get(k)) for k in ['painId','hookType','shareReason','hypothesis','series']},'slot':p.get('publishAt','')[11:16] or None,'shares_per_reach':ratio(r.get('shares'),r.get('reach')),'profile_visits_per_reach':ratio(r.get('profile_visits'),r.get('reach')),'checkpoint':'72時間以上' if r.get('age_h',0)>=72 else '24時間以上','checkpointExact':False,'hypothesisAssessment':'旧方針・分類なし' if not p.get('painId') else '比較母数と同等経過時間の基準待ち。効いたとは断定しない'}
  x['follows_per_reach']=ratio(r.get('follows'),r.get('reach'))
  x['saved_per_reach']=ratio(r.get('saved'),r.get('reach'))
  enriched.append(x)
  if b.get('comparisonPair'):pairs[b['comparisonPair']].append(x)
 comparisons=[]
 for pair,items in pairs.items():
  if len(items)!=2 or any(r.get('age_h',0)<72 for r in items):comparisons.append({'pair':pair,'status':'両方72時間以上の実測待ち'});continue
  a,b=items;comparisons.append({'pair':pair,'posts':[a['queue_id'],b['queue_id']],'shares':compare(a['shares_per_reach'],b['shares_per_reach']),'profile':compare(a['profile_visits_per_reach'],b['profile_visits_per_reach']),'limit':'題材・配信条件・母数・経過時間を併記。因果効果は断定しない'})
 groups=defaultdict(list)
 for r in enriched:
  if r['painId']:groups['|'.join(str(r[k]) for k in ['painId','hookType','shareReason','slot'])].append(r['queue_id'])
 return {'dm':{'monitorRequests':None,'sheetRequests':None,'sheetsSent':None,'sheetToMonitorConversations':None,'status':'未確認。ボス報告のみ別の非公開原票に保存'},'comparisonPairs':comparisons,'groups':dict(groups),'posts':enriched,'priority':['monitorRequests','sheetRequests','profile_visits','shares','saved','views']}
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--snapshot',type=Path,required=True);ap.add_argument('--repo',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
 if a.repo.resolve()==a.out.resolve() or a.repo.resolve() in a.out.resolve().parents:ap.error('Metrics must be stored outside the public repository')
 a.out.parent.mkdir(parents=True,exist_ok=True);result=review(json.loads(a.snapshot.read_text()),a.repo);a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'reviewedPosts':len(result['posts']),'groups':len(result['groups']),'dm':'未確認'},ensure_ascii=False))
