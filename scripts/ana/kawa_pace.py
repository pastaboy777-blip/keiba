#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""川崎：4コーナーの位置（前・中・後ろ＝3等分）ごとの3着内率を、ペース・距離・馬場・発走前の先行馬の数で分ける。

  python3 kawa_pace.py      harvest/ の結果だけを読む（通信なし・書き込みなし）

ユーザーの頼み「ペース別も測って」（2027-01-01）で作った。過去開催を測ってよいと言われたのはこの問いだけ。
「速い」は時計でなく、後3F−前3F が大きい（前半に飛ばした）鞍。前に行く馬＝近5走までの最初の角の相対位置の平均が0.2未満。
"""
import json,glob,os,sys,collections,statistics as st
HERE=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,HERE);os.chdir(HERE)
import kyou as K,keiko as Q
DD=(900,1400,1500,1600,2000)
allr=[]
for f in sorted(glob.glob('harvest/*_res.json')):
    b=f.split('/')[-1];v,md=b[:3],b[3:7]
    for k,r in json.load(open(f)).items(): allr.append((md,v,int(k),r))
allr.sort(key=lambda x:(x[0],x[1],x[2]))
print('期間',min(m for m,v,_,_ in allr if v=='kaw'),max(m for m,v,_,_ in allr if v=='kaw'),'日',len({m for m,v,_,_ in allr if v=='kaw'}))
# 馬ごとの最初の角の相対位置（その日より前だけ）
hist=collections.defaultdict(list);R=[]
for md in sorted({m for m,*_ in allr}):
    day=[x for x in allr if x[0]==md]
    for _,v,k,r in day:
        if v!='kaw' or r['dist'] not in DD: continue
        seq=(r.get('corner') or {}).get('4');p=K.pace(r)
        if not seq or not p: continue
        n=sum(map(len,seq));
        if n<5: continue
        hs=[]
        for w in r['rows']:
            if not w.get('chaku'): continue
            q=Q.pos_of(seq,w['ub'])
            if q is None: continue
            x=(q-1)/(n-1);hs.append((0 if x<1/3 else 1 if x<2/3 else 2,w['chaku']))
        H=[hist[w['name']][-5:] for w in r['rows']];kn=[h for h in H if h]
        nf=sum(st.mean(h)<.2 for h in kn) if len(kn)>=.7*len(H) else None
        R.append(dict(md=md,k=k,d=r['dist'],b=r['baba'],p=p[3],s=p[2],hs=hs,nf=nf,n=n))
    for _,v,k,r in day:
        for w in r['rows']:
            c=w.get('c1');m=len(r['rows'])
            if c and m>1: hist[w['name']].append((c-1)/(m-1))
def T(xs):
    a=[0]*3;b=[0]*3;c=[0]*3
    for r in xs:
        for z,ch in r['hs']: b[z]+=1;a[z]+=ch<=3;c[z]+=ch==1
    return ' '.join('%s%2.0f%%(%d/%d)'%(nm,100*x/y if y else 0,x,y) for nm,x,y in zip('前中後',a,b))+'  3内の内訳 '+'/'.join('%.0f'%(100*x/max(1,sum(a))) for x in a)+'  勝ち '+'/'.join('%.0f'%(100*x/max(1,sum(c))) for x in c)
print('全体',len(R),T(R))
for p in 'SMH': print(p,len([r for r in R if r['p']==p]),T([r for r in R if r['p']==p]))
print('--距離×ペース')
for d in DD:
    for p in 'SMH':
        x=[r for r in R if r['d']==d and r['p']==p]
        if x: print(d,p,len(x),T(x))
print('--距離の中で前後差の順に3等分（遅い/中/速い）')
for d in DD:
    X=sorted([r for r in R if r['d']==d],key=lambda r:r['s']);n=len(X)
    for i,nm in enumerate(('遅','中','速')):
        x=X[n*i//3:n*(i+1)//3];print(d,nm,len(x),'差%.1f〜%.1f'%(x[0]['s'],x[-1]['s']),T(x))
G=collections.defaultdict(list)
for d in DD:
    X=sorted([r for r in R if r['d']==d],key=lambda r:r['s']);n=len(X)
    for i,r in enumerate(X): r['t']=min(2,3*i//n);G[r['t']].append(r)
for t in range(3): print('合計','遅中速'[t],len(G[t]),T(G[t]))
print('--馬場×速さ')
for b in Q.BABA:
    for p in 'SMH':
        x=[r for r in R if r['b']==b and r['p']==p]
        if x: print(b,p,len(x),T(x))
print('--発走前：前に行く馬の数')
for lo,hi,nm in ((0,0,'0'),(1,1,'1'),(2,2,'2'),(3,3,'3'),(4,99,'4+')):
    x=[r for r in R if r['nf'] is not None and lo<=r['nf']<=hi]
    if x: print(nm,len(x),'H割合%.0f%% 速い3分の1 %.0f%%'%(100*sum(r['p']=='H' for r in x)/len(x),100*sum(r['t']==2 for r in x)/len(x)),T(x))
print('=== まとめ')
for nm,f in (('0-2',lambda r:r['nf'] is not None and r['nf']<=2),('3+',lambda r:r['nf'] is not None and r['nf']>=3)):
    x=[r for r in R if f(r)];print(nm,len(x),'速い3分の1',sum(r['t']==2 for r in x),T(x))
X=[r for r in R if r['d']!=900]
for p in 'SMH': x=[r for r in X if r['p']==p];print('900以外',p,len(x),T(x))
print('--馬場×距離の中の3等分')
for b in Q.BABA:
    for t in range(3):
        x=[r for r in R if r['b']==b and r['t']==t]
        if x: print(b,'遅中速'[t],len(x),T(x))
