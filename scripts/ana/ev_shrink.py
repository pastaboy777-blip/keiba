# 大井3年分で「過去走の本数で人気の目安へ寄せる重み k/(本数+k)」を比べる（CLAUDE.md ルール89）。
# python3 scripts/ana/ev_shrink.py
import sys,statistics as st
sys.path.insert(0,'/home/user/keiba/scripts/ana')
import ooi_keikou as K
rs=sorted(K.load('/home/user/keiba/scripts/ana/harvest_ooi3y'),key=lambda r:(r['day'],int(r['R'])))
hist={}
def wm(xs):
    ws=list(range(len(xs),0,-1)); return sum(x*w for x,w in zip(xs,ws))/sum(ws)
prior=lambda nin:0.22+0.044*(min(int(nin),12)-1)
def pos(h,nin,v,choku):
    c4=[x[1] for x in h if x[1] is not None]; c1=[x[0] for x in h if x[0] is not None]
    if choku:
        if not c4 and not c1: return None,0
        p=wm(c4) if c4 else wm(c1)
        if c1: p=0.7*p+0.3*wm(c1)
        n=len(c4) or len(c1)
    else:
        if not c1 and not c4: return None,0
        p=wm(c1) if c1 else wm(c4); n=len(c1) or len(c4)
    if nin:
        pr=prior(nin)
        if v['mode']=='cur':
            w=0.2 if choku else 0.15
        else:
            w=v['k']/(n+v['k'])
        p=(1-w)*p+w*pr
    return p,n
V=[dict(mode='cur')]+[dict(mode='sh',k=k) for k in (1.5,3)]
NP=[True]
res={}
for r in rs:
    rows=sorted(r["rows"],key=lambda x:x["ub"])  # 着順のまま並べると同点で上の着を拾う（リーク）
    if r['day']>='20250601':
        for choku in (True,False):
            key='_r4' if choku else '_r1'
            act=[x for x in rows if x[key] is not None]
            if len(act)<5: continue
            lead=min(act,key=lambda x:x[key])['ub']
            for vi,v in enumerate(V):
              for npr in NP:
                ps={}
                for x in sorted(rows, key=lambda x: x["ub"]):
                    p,n=pos(hist.get(x['name'],[]),x.get('nin'),v,choku)
                    ps[x['ub']]=(p,n)
                known=[p for p,n in ps.values() if p is not None]
                mid=st.median(known) if known else .5
                for u,(p,n) in ps.items():
                    if p is None: ps[u]=((prior(rows_n[u]) if npr and rows_n.get(u) else mid),0) if False else ps[u]
                full={}
                for x in sorted(rows, key=lambda x: x["ub"]):
                    p,n=ps[x['ub']]
                    if p is None: p=prior(x['nin']) if (npr and x.get('nin')) else mid
                    full[x['ub']]=p
                order=sorted(full,key=lambda u:full[u])
                N=len(order)
                e=sum(abs(order.index(x['ub'])/(N-1)-x[key]) for x in act)/len(act)
                d=res.setdefault((choku,vi,npr),[0,0,0,0])
                d[0]+=e*len(act);d[1]+=len(act);d[2]+=order[0]==lead;d[3]+=1
                # few-history subset error
    for x in sorted(rows, key=lambda x: x["ub"]):
        hist.setdefault(x['name'],[]).insert(0,(x['_r1'],x['_r4']))
        del hist[x['name']][5:]
for (choku,vi,npr),d in sorted(res.items()):
    print('直線' if choku else 'スタート',V[vi],'過去走なし→人気' if npr else '中央','ずれ %.4f 先頭 %.1f%% (%d鞍)'%(d[0]/d[1],100*d[2]/d[3],d[3]))
