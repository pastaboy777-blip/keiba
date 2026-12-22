"""「鞭を落とす」場面のアニメ（1920x1080・12秒・音つき）を全部プログラムで描く。

    python3 scripts/muchi_anime.py out.mp4          # 動画
    python3 scripts/muchi_anime.py --sheet out.png  # 12コマの確認用

実写は使っていない。人物・馬は架空。必要: node の playwright、ffmpeg、numpy
"""
import json, os, shutil, subprocess, sys, tempfile, wave
from concurrent.futures import ThreadPoolExecutor
import numpy as np

FPS, DUR, NW = 30, 12.0, 4
RUN = r"""
const {chromium}=require('playwright'),fs=require('fs');(async()=>{
const c=JSON.parse(fs.readFileSync(process.argv[2])),w=+process.argv[3],b=await chromium.launch();
const p=await b.newPage({viewport:{width:1920,height:1080}});
await p.setContent('<body style="margin:0;background:#000"><canvas id=c width=1920 height=1080 style="display:block"></canvas>');
await p.addScriptTag({content:c.scene});
for(let i=w;i<c.fr.length;i+=c.nw){await p.evaluate(t=>draw(t),c.fr[i]);
await p.screenshot({path:`${c.dir}/f${String(i).padStart(5,'0')}.jpg`,type:'jpeg',quality:93})}
await b.close()})().catch(e=>{console.error(e);process.exit(1)})"""

SCENE = r"""
const g=document.getElementById('c').getContext('2d'),INK='#14121c',{sin,cos,PI,max,min,abs}=Math;
const cl=(u,a=0,b=1)=>max(a,min(b,u)),ss=(a,b,t)=>{const u=cl((t-a)/(b-a));return u*u*(3-2*u)},mix=(a,b,u)=>a+(b-a)*u;
const rnd=i=>{const x=sin(i*127.1+3.7)*43758.5453;return x-Math.floor(x)};
g.lineCap=g.lineJoin='round';
function path(f){g.beginPath();f(g)}
function shape(f,fill,lw=7){path(f);g.lineWidth=lw;g.strokeStyle=INK;g.stroke();g.fillStyle=fill;g.fill()}
// 先細りの手足: 縁を先に描いてから中を塗る
function limb(pts,ws,col,o=4){for(const pass of [1,0]){g.fillStyle=pass?INK:col;
 for(let i=0;i<pts.length-1;i++){const [a,b]=[pts[i],pts[i+1]],r1=ws[i]/2+pass*o,r2=ws[i+1]/2+pass*o,n=Math.atan2(b[1]-a[1],b[0]-a[0])+PI/2;
  g.beginPath();g.arc(a[0],a[1],r1,n,n+PI);g.arc(b[0],b[1],r2,n+PI,n+2*PI);g.closePath();g.fill()}}}
const step=(p,a,l)=>[p[0]+sin(a)*l,p[1]+cos(a)*l];
function leg(front,x,y,ph,col,hoof){const a=.12+.72*cos(ph),b=max(0,-sin(ph));let p0=[x,y],p1,p2,p3;
 if(front){p1=step(p0,a,92);p2=step(p1,a-1.6*b,74);p3=step(p2,a-2.1*b+.25,34);limb([p0,p1,p2,p3],[50,27,17,18],col)}
 else{p1=step(p0,a*.6+.42,88);p2=step(p1,a-.62-.35*b,80);p3=step(p2,a*.9+.12-1.0*b,70);limb([p0,p1,p2,p3],[84,40,20,18],col)}
 const q=step(p3,front?a-2.1*b+.5:a*.9+.4-b,16);limb([p3,q],[20,27],hoof)}
function whip(x,y,a,L=150,k=1){g.save();g.translate(x,y);g.rotate(a);
 path(c=>{c.moveTo(-22,0);c.quadraticCurveTo(L*.5,-6*k,L,0)});g.strokeStyle=INK;g.lineWidth=13;g.stroke();g.strokeStyle='#2b2b33';g.lineWidth=7;g.stroke();
 path(c=>{c.moveTo(-22,0);c.lineTo(20,-1)});g.strokeStyle='#e8e8ee';g.lineWidth=8;g.stroke();
 shape(c=>c.roundRect(L-4,-9,34,18,5),'#f5d04a',5);g.restore()}
// o: ph 脚の位相 / arm 右手の角度 / hold 鞭を持つか / wa 鞭の角度 / look 手を見る / coat,cap,silk,hood,no
function horse(x,y,s,o){const {ph}=o,bob=sin(ph+.6)*9;g.save();g.translate(x,y+bob*s);g.scale(s,s);g.rotate(sin(ph-.5)*.045);
 const C=o.coat,D=o.dark;
 path(c=>c.ellipse(0,244-bob,230,18,0,0,7));g.fillStyle='#0006';g.fill();
 leg(true,118,22,ph+.55,D,'#1c1820');leg(false,-138,5,ph+PI+.5,D,'#1c1820');
 const tw=sin(ph*1.0)*16; // 尾
 shape(c=>{c.moveTo(-182,-52);c.bezierCurveTo(-250,-100,-300,-70+tw,-372,-46+tw);c.bezierCurveTo(-318,-30+tw,-330,-8+tw,-352,14+tw);c.bezierCurveTo(-285,2+tw,-230,-10,-184,-14)},o.mane,7);
 const nb=sin(ph+1.1)*12; // 首と頭の上げ下げ
 shape(c=>{c.moveTo(-190,-30);c.bezierCurveTo(-185,-92,-120,-98,-60,-78);c.bezierCurveTo(0,-66,50,-80,95,-92);
  c.bezierCurveTo(150,-122,190,-158+nb,232,-184+nb);c.lineTo(276,-128+nb);c.bezierCurveTo(230,-90+nb,196,-46,176,-4);
  c.bezierCurveTo(160,54,110,66,60,58);c.bezierCurveTo(-10,62,-60,42,-100,44);c.bezierCurveTo(-170,56,-200,20,-190,-30)},C,8);
 g.save();path(c=>{c.moveTo(-190,10);c.bezierCurveTo(-100,20,40,24,178,-14);c.lineTo(178,70);c.lineTo(-190,70)});g.clip(); // 腹の影
 path(c=>{c.moveTo(176,-4);c.bezierCurveTo(160,54,110,66,60,58);c.bezierCurveTo(-10,62,-60,42,-100,44);c.bezierCurveTo(-170,56,-200,20,-188,-10);c.closePath()});g.fillStyle=D;g.fill();g.restore();
 path(c=>{c.moveTo(-150,-66);c.quadraticCurveTo(-120,-84,-84,-72)});g.strokeStyle='#ffffff55';g.lineWidth=7;g.stroke();
 shape(c=>{c.moveTo(108,-98);for(let i=0;i<6;i++){const X=112+i*20,Y=-104-i*14+nb*i/6;c.quadraticCurveTo(X-20,Y-34+sin(ph+i)*7,X-34,Y-20+sin(ph+i)*7);c.lineTo(X+12,Y-8)}c.closePath()},o.mane,5);
 leg(true,128,18,ph,C,'#26202a');leg(false,-132,0,ph+PI,C,'#26202a');
 // 頭（覆面）
 g.save();g.translate(238,-160+nb);g.rotate(.62+nb*.006);
 shape(c=>{c.moveTo(-22,-28);c.lineTo(-10,-66);c.lineTo(10,-30)},o.hood,6);
 shape(c=>{c.moveTo(-26,-26);c.bezierCurveTo(20,-42,70,-22,122,-12);c.bezierCurveTo(140,-4,138,24,118,28);c.bezierCurveTo(80,30,50,44,10,42);c.bezierCurveTo(-24,38,-38,0,-26,-26)},C,7);
 shape(c=>{c.moveTo(-26,-26);c.bezierCurveTo(10,-40,40,-31,64,-25);c.lineTo(58,36);c.bezierCurveTo(30,44,0,44,-14,34);c.bezierCurveTo(-34,14,-36,-6,-26,-26)},o.hood,5);
 path(c=>c.ellipse(34,-6,14,12,0,0,7));g.fillStyle='#fff';g.fill();g.strokeStyle=INK;g.lineWidth=4;g.stroke();path(c=>c.arc(38,-5,7,0,7));g.fillStyle=INK;g.fill();
 path(c=>c.ellipse(122,2,5,4,0,0,7));g.fill();path(c=>{c.moveTo(126,18);c.lineTo(98,20)});g.lineWidth=4;g.stroke();g.restore();
 // ゼッケン
 shape(c=>{c.moveTo(-62,-80);c.lineTo(20,-74);c.lineTo(26,-6);c.lineTo(-64,-8);c.closePath()},'#fff',6);
 g.fillStyle=INK;g.font='900 40px Liberation Sans';g.textAlign='center';g.fillText(o.no,-46,-16);
 // 騎手
 const jy=sin(ph+2.2)*5;g.translate(0,jy);
 const hR=[168,-128+nb],sh=[86,-190],hip=[-42,-158];
 path(c=>{c.moveTo(hR[0],hR[1]);c.quadraticCurveTo(230,-120+nb,288,-108+nb)});g.strokeStyle=INK;g.lineWidth=5;g.stroke();
 if(!o.simple)limb([sh,[128,-142],hR],[30,24,18],o.silk2);
 limb([hip,[36,-116],[-14,-60]],[52,40,26],'#f4f4f6');limb([[-2,-78],[-20,-46],[12,-38]],[27,24,18],'#23212b');
 shape(c=>{c.moveTo(-72,-168);c.bezierCurveTo(-60,-206,10,-232,78,-222);c.bezierCurveTo(112,-214,108,-178,84,-166);c.bezierCurveTo(40,-150,0,-134,-40,-132);c.bezierCurveTo(-70,-136,-78,-150,-72,-168)},o.silk,7);
 g.save();path(c=>{c.moveTo(-72,-168);c.bezierCurveTo(-60,-206,10,-232,78,-222);c.bezierCurveTo(112,-214,108,-178,84,-166);c.bezierCurveTo(40,-150,0,-134,-40,-132);c.bezierCurveTo(-70,-136,-78,-150,-72,-168)});g.clip();
 g.fillStyle=o.silk2;for(const k of [-30,40]){g.beginPath();g.moveTo(k,-250);g.lineTo(k+28,-250);g.lineTo(k+10,-120);g.lineTo(k-18,-120);g.fill()}g.restore();
 // 顔: look で手のほう（後ろ下）を見る
 const lk=o.look||0;g.save();g.translate(128,-236);g.rotate(mix(.12,-.25,lk));if(lk>.5)g.scale(-1,1);
 shape(c=>c.ellipse(8,14,27,28,0,0,7),'#f3c79f',6);
 shape(c=>{c.moveTo(-36,8);c.bezierCurveTo(-40,-46,44,-50,42,2);c.lineTo(58,8);c.lineTo(42,13);c.closePath()},o.cap,7);
 path(c=>{c.moveTo(-14,-24);c.quadraticCurveTo(0,-34,14,-31)});g.strokeStyle='#ffffffaa';g.lineWidth=6;g.stroke();
 if(lk>.5){path(c=>c.arc(22,20,6,0,7));g.fillStyle='#fff';g.fill();g.lineWidth=3;g.strokeStyle=INK;g.stroke();path(c=>c.arc(23,21,2.5,0,7));g.fillStyle=INK;g.fill();path(c=>c.ellipse(20,35,6,5,0,0,7));g.fill()}
 else{shape(c=>c.roundRect(10,10,28,13,6),'#5ed0ff',4);path(c=>{c.moveTo(20,34);c.lineTo(30,32)});g.strokeStyle=INK;g.lineWidth=4;g.stroke()}
 g.restore();
 // 手前の腕
 if(o.arm!=null){const a=o.arm,e=step(sh,a,56),h=step(e,a+(o.el||0),54);if(o.hold)whip(h[0],h[1],o.wa);
  limb([sh,e,h],[34,27,20],o.silk);shape(c=>c.arc(h[0],h[1],13,0,7),'#f7f7f7',5);
  if(o.open)for(const k of [-.7,0,.7])limb([h,step(h,a+(o.el||0)+k,23)],[8,7],'#f7f7f7',3)}
 else{limb([sh,[118,-138+nb*.4],[hR[0]-12,hR[1]+4]],[34,27,20],o.silk);shape(c=>c.arc(hR[0]-8,hR[1]+4,13,0,7),'#f7f7f7',5);if(o.hold)whip(hR[0]-8,hR[1]+2,-2.5)}
 g.restore()}
const HERO={coat:'#4b3a3c',dark:'#31262b',mane:'#17131a',hood:'#3558d8',cap:'#ff7a2e',silk:'#19a39a',silk2:'#ffffff',no:'7'};
const R1={coat:'#8a5230',dark:'#603820',mane:'#2a1812',hood:'#8a5230',cap:'#ffd92e',silk:'#d8344a',silk2:'#ffffff',no:'5',simple:1};
const R2={coat:'#6b4028',dark:'#482a1c',mane:'#1f120e',hood:'#e9e9ee',cap:'#3aa85a',silk:'#7c56d8',silk2:'#ffe14a',no:'6',simple:1};
function bg(sc,hz=430){let s=g.createLinearGradient(0,0,0,hz);s.addColorStop(0,'#0b1030');s.addColorStop(1,'#2b3a78');g.fillStyle=s;g.fillRect(-100,-100,2120,hz+100);
 const mod=(v,m)=>((v%m)+m)%m;
 g.fillStyle='#1a2250';for(let i=0;i<9;i++){const x=mod(i*280-sc*.08,2520)-300,h=60+rnd(i)*120;g.fillRect(x,hz-h-30,190,h);g.fillStyle='#ffe9a0';for(let k=0;k<8;k++)if(rnd(i*9+k)>.4)g.fillRect(x+16+(k%4)*42,hz-h-12+(k>>2)*34,15,13);g.fillStyle='#1a2250'}
 for(let i=0;i<4;i++){const x=mod(i*700-sc*.2,2800)-400;g.fillStyle='#0d1230';g.fillRect(x-6,80,12,hz-80);const r=g.createRadialGradient(x,80,5,x,80,190);r.addColorStop(0,'#fffbe0');r.addColorStop(.12,'#fff3b5cc');r.addColorStop(1,'#fff3b500');g.fillStyle=r;g.fillRect(x-190,-110,380,380)}
 g.fillStyle='#2f8a3e';g.fillRect(-100,hz-40,2120,60);g.fillStyle='#58b84e';for(let i=0;i<46;i++){const x=mod(i*50-sc*.55,2300)-150;g.beginPath();g.arc(x,hz-38,32,PI,0);g.fill()}
 s=g.createLinearGradient(0,hz,0,1080);s.addColorStop(0,'#8d7457');s.addColorStop(1,'#b8966c');g.fillStyle=s;g.fillRect(-100,hz+20,2120,800);
 // 内ラチ
 for(let i=0;i<12;i++){const x=mod(i*220-sc*.8,2640)-300;path(c=>{c.moveTo(x,hz+10);c.quadraticCurveTo(x+4,hz+60,x+26,hz+96)});g.strokeStyle=INK;g.lineWidth=20;g.stroke();g.strokeStyle='#eef1f6';g.lineWidth=12;g.stroke()}
 g.fillStyle=INK;g.fillRect(-100,hz-10,2120,34);g.fillStyle='#fff';g.fillRect(-100,hz-5,2120,24);g.fillStyle='#c3cbdc';g.fillRect(-100,hz+12,2120,7);
 for(let i=0;i<60;i++){const d=rnd(i+50),y=hz+120+d*520,x=mod(rnd(i)*2400-sc*(.85+d*.6),2400)-240;g.fillStyle=i%2?'#7b624777':'#d9b98a88';g.beginPath();g.ellipse(x,y,50+d*90,3+d*5,0,0,7);g.fill()}}
function dust(x,y,t,n,s=1){for(let i=0;i<n;i++){const k=(t*2.2+rnd(i))%1,a=rnd(i+9);g.globalAlpha=(1-k)*.55;g.fillStyle=i%3?'#d8bd95':'#a98a62';g.beginPath();g.arc(x-(k*260+a*60)*s,y-(k*90*a+10)*s,(10+k*42*a+8)*s,0,7);g.fill()}
 g.globalAlpha=1;for(let i=0;i<n/2;i++){const k=(t*2.8+rnd(i+30))%1,a=rnd(i+70);g.fillStyle='#6e5538';g.beginPath();g.arc(x-k*330*s,y-sin(k*PI)*150*a*s,(5+a*6)*s,0,7);g.fill()}}
function rays(cx,cy,t,c1,c2,r0){g.fillStyle=c1;g.fillRect(0,0,1920,1080);g.fillStyle=c2;const f=Math.floor(t*12);for(let i=0;i<46;i++){const a=(i+rnd(i+f*7)*.8)/46*2*PI,w=.02+rnd(i*3+f)*.04;g.beginPath();g.moveTo(cx+cos(a)*r0*(1+rnd(i+f)*.35),cy+sin(a)*r0*(1+rnd(i+f)*.35));g.lineTo(cx+cos(a-w)*2300,cy+sin(a-w)*2300);g.lineTo(cx+cos(a+w)*2300,cy+sin(a+w)*2300);g.fill()}}
function speed(t,n=26){const f=Math.floor(t*15);g.strokeStyle='#ffffff88';for(let i=0;i<n;i++){const y=rnd(i*5+f)*1080;if(y>330&&y<820)continue;const x=rnd(i*3+f)*1900;g.lineWidth=2+rnd(i+f)*4;g.beginPath();g.moveTo(x,y);g.lineTo(x+220+rnd(i)*380,y);g.stroke()}}
function word(tx,x,y,s,rot,col,sc=1){g.save();g.translate(x,y);g.rotate(rot);g.scale(sc,sc);g.transform(1,0,-.15,1,0,0);g.font=`900 ${s}px IPAGothic`;g.textAlign='center';g.textBaseline='middle';g.strokeStyle=INK;g.lineWidth=s*.24;g.strokeText(tx,0,0);g.strokeStyle='#fff';g.lineWidth=s*.13;g.strokeText(tx,0,0);g.strokeStyle=g.fillStyle=col;g.lineWidth=s*.045;g.strokeText(tx,0,0);g.fillText(tx,0,0);g.restore();g.textBaseline='alphabetic'}
const pop=u=>u<=0?0:u>=1?1:1+2.7*(u-1)**3+1.7*(u-1)**2;
function draw(t){g.setTransform(1,0,0,1,0,0);g.globalAlpha=1;g.fillStyle='#000';g.fillRect(0,0,1920,1080);
 if(t<4.2)c1(t);else if(t<6.4)c2(t-4.2);else if(t<8.4)c3(t-6.4);else c4(t-8.4);
 g.setTransform(1,0,0,1,0,0);for(const k of [4.2,6.4,8.4]){const d=t-k;if(d>=0&&d<.14){g.globalAlpha=1-d/.14;g.fillStyle='#fff';g.fillRect(0,0,1920,1080);g.globalAlpha=1}}
 if(t>11.6){g.globalAlpha=ss(11.6,11.97,t);g.fillStyle='#000';g.fillRect(0,0,1920,1080);g.globalAlpha=1}}
// カット1: 先頭で逃げる。鞭を振りかぶって振る
function c1(t){const z=1+ss(2.4,4.2,t)*.28,sc=t*1500;g.save();g.translate(960,560);g.scale(z,z);g.translate(-960-ss(2.4,4.2,t)*70,-560);
 bg(sc);dust(300-t*20,790,t,14,.7);horse(330-t*34,610,.72,{...R2,ph:t*14+2,hold:0});horse(130-t*22,665,.8,{...R1,ph:t*14+4,hold:0});
 dust(860,890,t,20);
 const w=ss(2.2,3.0,t),hit=ss(3.45,3.62,t),arm=mix(mix(.9,-2.3,w),-.75,hit),up=t>2.0;
 horse(1070,630,1.12,{...HERO,ph:t*14,hold:1,arm:up?mix(.9,arm,ss(2,2.2,t)):null,el:mix(.5,-.3,w),wa:mix(mix(-2.5,-2.2,w),2.75,hit)});g.restore();
 speed(t);const s=pop((t-3.5)/.2);if(s)word('ビュッ',480,240,170,-.12,'#ffd42e',s)}
// カット2: 手元のアップ、すっぽ抜ける（スロー）
function c2(t){const sh=t<.35?(1-t/.35)*16:0;g.save();g.translate(sin(t*90)*sh,cos(t*77)*sh);rays(900,560,t,'#ff9a3c','#ffd873',430);
 const k=ss(.25,2.2,t),hx=760+sin(t*3)*8,hy=560;
 const wx=mix(hx+60,1470,k),wy=mix(hy-10,330,ss(.25,1.2,t))+max(0,t-1.2)**2*260,wa=mix(-.35,-.35+PI*1.7,k);
 g.save();g.translate(wx,wy);g.scale(3.1,3.1);whip(0,0,wa,150,1+sin(t*9)*2);g.restore();
 const op=ss(.15,.5,t);limb([[-140,960],[300,760],[hx-70,hy+40]],[300,240,150],HERO.silk,10);g.save();g.lineCap='butt';for(const [q,v,W] of [[.3,.5,262],[.72,.84,196]]){const A=[300,760],B=[hx-70,hy+40];path(c=>{c.moveTo(mix(A[0],B[0],q),mix(A[1],B[1],q));c.lineTo(mix(A[0],B[0],v),mix(A[1],B[1],v))});g.strokeStyle='#fff';g.lineWidth=mix(240,150,(q+v)/2)-2;g.stroke()}g.restore();
 limb([[hx-60,hy+30],[hx+20,hy]],[165,160],'#fdfdfd',9);
 for(let i=0;i<4;i++){const a=mix(1.5,-.75+i*.36,op),b=mix(2.9,-.7+i*.36,op),p=[hx+62-i*4,hy-62+i*40],q=[p[0]+cos(a)*78,p[1]+sin(a)*52],r=[q[0]+cos(b)*68,q[1]+sin(b)*50];limb([p,q,r],[52,48,40],'#fdfdfd',8)}
 limb([[hx-20,hy-60],[hx+mix(40,10,op),hy-150],[hx+mix(100,40,op),hy-mix(130,235,op)]],[62,54,44],'#fdfdfd',8);
 for(let i=0;i<7;i++){const u=cl((t-.3)*1.1),a=-1.2+i*.4;if(u>0&&u<1){path(c=>{c.moveTo(hx+130+cos(a)*(120+u*200),hy+sin(a)*(120+u*200));c.lineTo(hx+130+cos(a)*(170+u*260),hy+sin(a)*(170+u*260))});g.strokeStyle='#fff';g.lineWidth=14*(1-u);g.stroke()}}
 g.restore();const s=pop((t-.55)/.22);if(s)word('スポッ！',560,215,210,-.1,'#ff3b4e',s)}
// カット3: 地面に落ちる。後ろの馬が通り過ぎる
function c3(t){const g1=g.createLinearGradient(0,0,0,1080);g1.addColorStop(0,'#5f4a36');g1.addColorStop(.35,'#9c7e59');g1.addColorStop(1,'#c7a57a');g.fillStyle=g1;g.fillRect(0,0,1920,1080);
 for(let i=0;i<70;i++){const d=rnd(i+4),y=330+d*760;g.fillStyle=i%2?'#7b6247':'#dcc096';g.globalAlpha=.5;g.beginPath();g.ellipse(rnd(i)*1960,y,20+d*70,4+d*10,0,0,7);g.fill()}g.globalAlpha=1;
 const L=.42;let y,a;if(t<L){const u=t/L;y=mix(-200,782,u*u);a=2.2+u*4.3}else{const u=cl((t-L)/.4);y=782-sin(u*PI)*110;a=mix(6.5,6.27,u)+sin(u*PI)*.5}
 g.fillStyle='#0005';g.beginPath();g.ellipse(960,790,330*cl(t/L),24,0,0,7);g.fill();
 const legs=()=>{for(let k=0;k<2;k++){const X=-900+(t-.75-k*.32)*3300;if(X>-900&&X<2900)horse(X,-70+k*30,2.0,{...(k?R2:R1),ph:t*12+k*2,hold:0})}};legs();
 g.save();g.translate(790,y);g.scale(2.3,2.3);whip(0,0,a);g.restore();
 if(t>L&&t<L+.6){const u=(t-L)/.6;for(let i=0;i<18;i++){const an=PI+rnd(i)*PI;g.globalAlpha=1-u;g.fillStyle=i%2?'#e3c89c':'#8a6c49';g.beginPath();g.arc(960+cos(an)*u*430*(.4+rnd(i+5)),790+sin(an)*u*230*rnd(i+7),14+u*34*rnd(i+2),0,7);g.fill()}g.globalAlpha=1}
 const s=pop((t-L)/.18);if(s)word('ポトッ',1440,300,170,.08,'#4bb4ff',s)}
// カット4: 空の手を見て驚き、そのまま手綱で追って先頭のまま走り去る
function c4(t){const sc=(t+9)*1500,go=ss(1.6,3.5,t);bg(sc);
 horse(240-t*20,612,.72,{...R2,ph:t*14+2,hold:0});horse(60+t*10,665,.8,{...R1,ph:t*14+4,hold:0});
 const lk=t<1.45,x=960+go*go*500;dust(x-210,890,t,22);
 horse(x,630,1.12,{...HERO,ph:t*(lk?14:16),hold:0,look:lk?1:0,arm:lk?-1.35:null,el:-.75,open:1});speed(t,lk?14:36);
 if(lk){const s=pop((t-.15)/.2);if(s)word('ない！？',500,250,190,-.1,'#ff3b4e',s);
  if(t>.3){shape(c=>{const X=x+225,Y=300+((t*1.5)%1)*20;c.moveTo(X,Y);c.quadraticCurveTo(X+24,Y+34,X,Y+42);c.quadraticCurveTo(X-24,Y+34,X,Y)},'#8fe0ff',6)}}
 else{const s=pop((t-1.55)/.22);if(s)word('手で追う！',620,240,170,-.08,'#ffd42e',s)}}
"""


def audio(path):
    sr, n = 44100, int(44100 * DUR)
    x, r = np.zeros(n), np.random.default_rng(1)

    def add(t, y, v):
        i = int(t * sr); y = y[:max(0, n - i)]; x[i:i + len(y)] += y * v

    def hit(f, d, nz=.3):
        k = np.arange(int(d * 5 * sr)) / sr
        return np.exp(-k / d) * (np.sin(2 * np.pi * f * k * np.exp(-k * 6)) + nz * r.standard_normal(len(k)))

    def whoosh(d):
        m = int(d * sr); w = np.convolve(r.standard_normal(m), np.ones(9) / 9, "same")
        return w * np.sin(np.pi * np.arange(m) / m) ** 2 * 2.5

    T = 2 * np.pi / 14
    for a, b, v in ((0, 4.2, .5), (6.9, 8.3, .55), (8.4, 11.9, .5)):   # 蹄の音
        for t in np.arange(a, b, T):
            for d, q in ((0, .7), (.09, .85), (.18, 1)):
                add(t + d, hit(85, .035), v * q)
    add(3.35, whoosh(.35), .6); add(4.4, whoosh(1.1), .3)
    k = np.arange(int(.35 * sr)) / sr
    add(4.75, np.sin(2 * np.pi * (420 * k + 900 * k * k)) * np.exp(-k * 7), .4)
    add(6.82, hit(420, .03, .5), .7); add(7.22, hit(330, .025, .5), .35)
    add(8.55, np.sin(2 * np.pi * 880 * k) * np.exp(-k * 9), .3); add(8.68, np.sin(2 * np.pi * 1175 * k) * np.exp(-k * 9), .3)
    x *= np.minimum(1, (DUR - np.arange(n) / sr) / .4)
    x = np.tanh(x) / max(1e-6, np.abs(np.tanh(x)).max()) * .8
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((x * 32767).astype("<i2").tobytes())


def main():
    a = sys.argv[1:]
    sheet = "--sheet" in a
    a = [q for q in a if q != "--sheet"]
    if len(a) != 1:
        sys.exit(__doc__)
    out = os.path.abspath(a[0])
    fr = [.6, 2.7, 3.3, 3.8, 4.5, 5.2, 6.0, 6.75, 7.6, 8.0, 9.3, 10.8] if sheet else [i / FPS for i in range(int(FPS * DUR))]
    d = tempfile.mkdtemp(prefix="muchi_")
    try:
        cp, jp = d + "/c.json", d + "/r.js"
        json.dump(dict(scene=SCENE, fr=fr, dir=d, nw=NW), open(cp, "w")); open(jp, "w").write(RUN)
        with ThreadPoolExecutor(NW) as ex:
            for r in ex.map(lambda w: subprocess.run(["node", jp, cp, str(w)], capture_output=True, text=True), range(NW)):
                if r.returncode:
                    sys.exit(r.stderr[-1500:])
        ff = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", d + "/f%05d.jpg"]
        if sheet:
            subprocess.run(ff + ["-vf", "scale=800:-1,tile=3x4", "-frames:v", "1", out], check=True)
        else:
            audio(d + "/a.wav")
            subprocess.run(ff + ["-i", d + "/a.wav", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
                                 "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out], check=True)
        print(out)
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    main()
