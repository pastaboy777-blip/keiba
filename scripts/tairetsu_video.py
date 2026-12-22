"""隊列図（tojitsu.py --hyojun の zu.html 2枚）をつないで縦型 mp4 にする。

    python3 scripts/tairetsu_video.py <R>R_1start/zu.html <R>R_2choku/zu.html out.mp4

動き: 枠順に横一列 → 最初のコーナーの図の位置 → 直線の図の位置 → まとめ。
馬の位置は2枚の図の left/top をそのまま読む（横は全馬同じ倍率で広げるだけ）。
2枚の間は滑らかにつないだだけで、道中の実データではない。着順も出さない。
左が前の図（浦和800m・2000mなど）は向きを決めていないので止める。

必要: node の playwright、ffmpeg
"""
import json, os, subprocess, sys, tempfile, shutil
from concurrent.futures import ThreadPoolExecutor

FPS, DUR, NW = 30, 16.0, 4

PAGE_JS = r"""
const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const [,,cfgp,w,nw]=process.argv;const c=JSON.parse(fs.readFileSync(cfgp));
const b=await chromium.launch();
const read=async f=>{const p=await b.newPage();await p.goto('file://'+f);
 const r=await p.evaluate(()=>{const q=(s,e=document)=>e.querySelector(s),t=s=>q(s)?.textContent||'';
 return {css:[...document.querySelectorAll('style')].map(x=>x.textContent).join('\n'),
 kick:t('.kicker'),rn:t('.rn'),rt:t('.rt'),rd:t('.rd'),kd:t('.kd'),view:t('.view p'),
 pace:t('.pace').replace(/（.*/,''),peff:(q('.peff')?.firstChild?[...q('.peff').childNodes].filter(n=>n.className!='pnum').map(n=>n.textContent).join(''):''),
 pc:q('.pace')?.className||'',
 hdl:[...document.querySelectorAll('.hdl')].map(h=>[q('.tag',h)?.textContent||'',q('.nmx',h)?.textContent||'']),
 obi:['a','b','c'].map(k=>{const e=q('.obi.'+k);return e?[e.offsetLeft,e.offsetWidth]:null}),
 h:[...document.querySelectorAll('.horse')].map(e=>({n:+q('.n',e).textContent,x:parseFloat(e.style.left),y:parseFloat(e.style.top),
  nm:q('.nm',e).textContent,bg:q('.n',e).style.background,fg:q('.n',e).style.color,fig:q('.fig',e).outerHTML,
  s4:!!q('.sente4',e),ana:!!q('.anam',e),sm:q('.sm',e)?.textContent||''}))}});
 await p.close();return r};
const A=await read(c.a),B=await read(c.b);
for(const z of [A,B]) if(!z.kd.includes('右が前')){console.error('左が前の図には未対応です: '+z.kd);process.exit(3)}
const na=A.h.map(h=>h.n).sort()+'',nb=B.h.map(h=>h.n).sort()+'';
if(na!==nb||!A.h.length){console.error('2枚の馬番がそろっていません');process.exit(3)}
const p=await b.newPage({viewport:{width:1080,height:1920}});
await p.setContent('<!doctype html><meta charset=utf-8><body></body>');
await p.addScriptTag({content:c.scene});await p.evaluate(({A,B})=>init(A,B,A.css),{A,B});
await p.evaluate(()=>Promise.all([...document.images].map(i=>i.decode())));
for(let f=+w;f<c.n;f+=+nw){await p.evaluate(t=>seek(t),f/c.fps);
 await p.screenshot({path:`${c.dir}/f${String(f).padStart(5,'0')}.jpg`,type:'jpeg',quality:93})}
await b.close()})().catch(e=>{console.error(e);process.exit(1)});
"""

SCENE = r"""
const S=1.45, KX=1.75, X0=250, TOP=360, TH=1290;
const T={go:2.2,c1:6.0,h1:7.6,st:11.2,sum:12.0};
const ease=u=>{u=Math.max(0,Math.min(1,u));return u*u*u*(u*(6*u-15)+10)};
const fade=(t,a,d=.35)=>Math.max(0,Math.min(1,(t-a)/d));
let H=[],$={},AA,BB;
function el(par,cls,html=''){const e=document.createElement('div');e.className=cls;e.innerHTML=html;par.appendChild(e);return e}
function init(A,B,css){AA=A;BB=B;
 const s=document.createElement('style');s.textContent=css+`
 html,body{margin:0!important;padding:0!important;width:1080px!important;height:1920px;overflow:hidden;background:#0b0c0f;color:#fff}
 .v{position:absolute;white-space:nowrap}.vh{left:44px;top:52px;font-size:30px;color:#f0453a;font-weight:700;letter-spacing:2px}
 .vr{left:44px;top:96px;font-size:62px;font-weight:800}.vd{left:44px;top:182px;font-size:32px;color:#c9ccd3}
 .vp{right:44px;top:176px;font-size:34px;font-weight:800;padding:6px 20px;border:3px solid #8d2b2b;border-radius:14px;background:#35171a;color:#ff9189}
 .ph{left:44px;top:252px;font-size:46px;font-weight:800;color:#ffd35c}
 .dir{right:44px;top:270px;font-size:27px;color:#c9ccd3}
 .tr{position:absolute;left:0;top:${TOP}px;width:1080px;height:${TH}px;overflow:hidden;background:#5b4a3f;border-top:9px solid #e6e6e6;box-sizing:border-box}
 .gr{position:absolute;inset:0 -200px 0 0;background:repeating-linear-gradient(90deg,#0000 0 126px,#0002 126px 132px)}
 .bd{position:absolute;top:0;bottom:0}.bt{position:absolute;bottom:14px;font-size:28px;font-weight:800;padding:3px 14px;border-radius:8px}
 .hw{position:absolute;left:0;top:0;width:130px;text-align:center;transform-origin:0 0}
 .hw .fig{position:relative}.lb{white-space:nowrap;font-size:18px;font-weight:700;text-shadow:0 0 4px #000,0 0 4px #000;margin-left:-40px;width:210px}
 .lb i{display:inline-block;font-style:normal;width:25px;height:25px;line-height:25px;border-radius:50%;margin-right:4px;text-shadow:none;border:1.5px solid #111;text-align:center;font-size:17px}
 .lb u{text-decoration:none}
 .tg{white-space:nowrap;margin-left:-40px;width:210px;font-size:14px;font-weight:800}.tg b{display:inline-block;border-radius:5px;padding:1px 7px;margin:1px 2px}
 .ft{left:44px;top:1672px;width:992px;white-space:normal;font-size:36px;line-height:1.5;font-weight:700}
 .sm3{left:44px;top:1664px;width:1020px;white-space:nowrap;font-size:28px;line-height:1.8;font-weight:700}
 .sm3 span{display:inline-block;border-radius:8px;padding:0 14px;margin-right:14px;color:#111}
 .nt{left:44px;top:1872px;font-size:23px;color:#8f939c}`;document.head.appendChild(s);
 const b=document.body;b.innerHTML='';
 el(b,'v vh',A.kick);el(b,'v vr',A.rn+' '+(A.rd.split('／').pop().trim()));el(b,'v vd',A.rt+'発走　'+A.rd.split('／').slice(0,2).join('／'));
 const vr=b.querySelector('.vr');for(let f=62;vr.scrollWidth>992&&f>30;f-=2)vr.style.fontSize=f+'px';
 el(b,'v vp',A.pace);$.ph=el(b,'v ph');el(b,'v dir','上がラチ沿い　右が前 →');
 const tr=el(b,'tr');$.gr=el(tr,'gr');
 $.bd=['a','b','c'].map((k,i)=>{const d=el(tr,'bd');d.style.background=['#8a2f2a66','#6a5f1066','#50505a44'][i];
  const l=el(tr,'bt',['前','中','後ろ'][i]);l.style.background=['#e8322e','#a88a10','#5d5f6b'][i];return [d,l]});
 const maxY=Math.max(...A.h.map(h=>h.y),...B.h.map(h=>h.y)),KY=Math.min(1.5,(TH-190)/maxY);
 const m=new Map(B.h.map(h=>[h.n,h])),so=[...A.h].sort((p,q)=>p.n-q.n),pit=Math.min(97,(TH-120)/so.length);
 H=so.map((h,i)=>{const z=m.get(h.n),w=el(tr,'hw',h.fig+`<div class=lb><i style="background:${h.bg};color:${h.fg}">${h.n}</i><u>${h.nm}</u></div>`);
  const tg=el(w,'tg',(z.s4?'<b style="background:#e0243c">4角先頭候補</b>':'')+(z.ana?'<b style="background:#ffb01f;color:#111">穴</b>':'')+(z.sm?`<b style="background:#5fdc7c;color:#111">${z.sm}</b>`:''));
  return {w,tg,nm:w.querySelector('u'),fig:w.querySelector('.fig'),i,ks:(z.s4||z.ana||!!z.sm),g:[150,10+i*pit],a:[(h.x-X0)*KX,h.y*KY+12],b:[(z.x-X0)*KX,z.y*KY+12]}});
 $.ft=el(b,'v ft');$.s3=el(b,'v sm3');
 $.s3.innerHTML='<div><span style="background:#ff6b62">4角先頭候補</span>'+B.h.filter(h=>h.s4).map(h=>h.n+' '+h.nm).join('　')+'</div>'+
  [['終い上位','#5fdc7c',B.h.filter(h=>h.sm).sort((p,q)=>p.sm<q.sm?-1:1)],['穴','#ffb01f',B.h.filter(h=>h.ana)]].filter(r=>r[2].length).map(r=>`<div><span style="background:${r[1]}">${r[0]}</span>${r[2].map(h=>h.n+' '+h.nm).join('　')}</div>`).join('');
 el(b,'v nt','予想の隊列をつないだ想定図です。実際のレース映像・着順ではありません。');
}
function seek(t){
 const u1=ease((t-T.go)/(T.c1-T.go)),u2=ease((t-T.h1)/(T.st-T.h1)),run=t>T.go;
 const phase=t<T.go?0:t<T.h1?1:t<T.st-.6?2:3;
 $.ph.textContent=['スタート','最初のコーナーへ','道中 → 直線へ','直線の隊列'][phase];
 const s=AA.view.split('。');
 $.ft.textContent=[AA.peff,s[0]+'。'+(s[1]?s[1]+'。':''),AA.peff,''][phase];
 $.s3.style.opacity=fade(t,T.sum);
 // 地面は加速してから一定で流す
 const r=Math.max(0,t-T.go),d=r<1.5?r*r/3*900:(r-.75)*900;$.gr.style.transform=`translateX(${-(d%132)}px)`;
 const op=fade(t,T.c1-1,.8);
 $.bd.forEach(([dv,l],i)=>{const p=AA.obi[i],q=BB.obi[i];if(!p||!q){dv.style.opacity=l.style.opacity=0;return}
  const lo=(p[0]+(q[0]-p[0])*u2-X0)*KX,w=(p[1]+(q[1]-p[1])*u2)*KX,x=Math.max(0,lo),e=i==0?1080:Math.min(1080,lo+w);
  dv.style.left=x+'px';dv.style.width=Math.max(0,e-x)+'px';l.style.left=(x+10)+'px';dv.style.opacity=l.style.opacity=op});
 // 入れ替わりの間は馬名が重なって読めないので番号だけにする
 const mv=Math.max(Math.sin(Math.PI*u1),Math.sin(Math.PI*u2)),no=1-Math.min(1,mv*2.5);
 for(const h of H){h.nm.style.opacity=no;const f=(k)=>{let v=h.g[k]+(h.a[k]-h.g[k])*u1;return v+(h.b[k]-h.a[k])*u2};
  h.w.style.transform=`translate(${f(0)-65*S}px,${f(1)}px) scale(${S})`;
  const ph=t*13+h.i*1.9,amp=run?1:0;h.fig.style.transform=`translateY(${amp*Math.sin(ph)*2.6}px) rotate(${amp*Math.cos(ph)*2.4}deg)`;
  h.tg.style.opacity=fade(t,T.st);h.w.style.zIndex=Math.round(f(1))}
}
"""


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    a, b, out = map(os.path.abspath, sys.argv[1:])
    d = tempfile.mkdtemp(prefix="tairetsu_")
    try:
        cfg = dict(a=a, b=b, dir=d, fps=FPS, n=int(FPS * DUR), scene=SCENE)
        cp, jp = os.path.join(d, "cfg.json"), os.path.join(d, "r.js")
        json.dump(cfg, open(cp, "w"))
        open(jp, "w").write(PAGE_JS)
        with ThreadPoolExecutor(NW) as ex:
            rs = list(ex.map(lambda w: subprocess.run(["node", jp, cp, str(w), str(NW)],
                                                      capture_output=True, text=True), range(NW)))
        for r in rs:
            if r.returncode:
                sys.exit("★ 止めました: " + r.stderr[-800:])
        os.makedirs(os.path.dirname(out), exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", d + "/f%05d.jpg",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", out], check=True)
        print(out)
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    main()
