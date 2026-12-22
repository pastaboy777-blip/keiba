// 図をまとめて画像にして、**隠れている札**を数える。kyou.py から呼ぶ。
//   node kyou_shot.js <jobs.json>    jobs = [{html, png, yoke}]
// yoke=true のときだけ、札が次の段の馬に隠れるぶん段を下へ送る。
//   動かすのは**縦の間隔だけ**。横位置（前後）・段の順・札の中身は変えない。
//   赤丸（.ring）のある図は位置が合わなくなるので触らない。
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const jobs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));

function measure() {
  const out = [];
  for (const tr of document.querySelectorAll('.track')) {
    const hs = [...tr.querySelectorAll('.horse')].map(h => ({
      ub: h.querySelector('.n').textContent.trim(),
      txt: [...h.querySelectorAll('.n,.nm'), ...[...h.children].filter(c => c.tagName === 'SPAN')]
        .map(e => ({ s: e.textContent.trim(), r: e.getBoundingClientRect() })),
      fig: (h.querySelector('.fig .hv') || h.querySelector('.fig svg')).getBoundingClientRect() }));
    const ov = (a, b) => Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) *
                         Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
    // あとに書かれた馬が上に載る。先の馬の字が2割以上かくれたら数える
    for (let i = 0; i < hs.length; i++) for (const t of hs[i].txt) {
      const area = t.r.width * t.r.height;
      for (let j = i + 1; j < hs.length; j++) {
        const hit = Math.max(ov(t.r, hs[j].fig), ...hs[j].txt.map(x => ov(t.r, x.r)));
        if (area && hit / area >= 0.2) { out.push(`${hs[i].ub}「${t.s}」←${hs[j].ub}`); break; }
      }
    }
    // 馬の絵（ゼッケン）が、あとの馬の札にかくれていないか
    for (let i = 0; i < hs.length; i++) for (let j = i + 1; j < hs.length; j++) {
      const f = hs[i].fig, hit = hs[j].txt.reduce((s, x) => s + ov(f, x.r), 0);
      if (hit / (f.width * f.height) >= 0.12) out.push(`${hs[i].ub}の絵←${hs[j].ub}の札`);
    }
  }
  return out;
}

function yoke() {
  for (const tr of document.querySelectorAll('.track')) {
    if (tr.querySelector('.ring')) continue;
    const hs = [...tr.querySelectorAll('.horse')];
    const tops = [...new Set(hs.map(h => parseFloat(h.style.top)))].sort((a, b) => a - b);
    const box = h => { const rs = [h.querySelector('.lab'), ...[...h.children].filter(c => c.tagName === 'SPAN')]
        .map(e => e.getBoundingClientRect());
      const f = h.querySelector('.fig').getBoundingClientRect();
      return { l: Math.min(f.left, ...rs.map(r => r.left)), r: Math.max(f.right, ...rs.map(r => r.right)),
               t: f.top, b: Math.max(...rs.map(r => r.bottom)) }; };
    const lane = tops.map(t => hs.filter(h => parseFloat(h.style.top) === t));
    let add = 0;
    for (let k = 1; k < lane.length; k++) {
      let need = 0;
      const up = lane.slice(0, k).flat().map(box);
      for (const h of lane[k]) { const b = box(h);
        for (const u of up) if (Math.min(u.r, b.r) - Math.max(u.l, b.l) > 2) need = Math.max(need, u.b - (b.t + add) + 3); }
      if (need > 0) add += need;
      if (add) for (const h of lane[k]) h.style.top = (parseFloat(h.style.top) + add) + 'px';
    }
    const T = tr.getBoundingClientRect();
    const low = Math.max(...hs.map(h => box(h).b)) - T.top + 8;
    tr.style.height = Math.max(parseFloat(tr.style.height) + add, low) + 'px';
  }
}

(async () => {
  const br = await chromium.launch();
  const ctx = await br.newContext({ viewport: { width: 1068, height: 900 }, deviceScaleFactor: 2 });
  const res = []; let n = 0;
  const work = async () => {
    const pg = await ctx.newPage();
    while (n < jobs.length) {
      const i = n++, j = jobs[i];
      await pg.setViewportSize({ width: 1068, height: 900 });
      await pg.goto('file://' + path.resolve(j.html), { waitUntil: 'load' });
      if (j.yoke) await pg.evaluate(yoke);
      const kakure = await pg.evaluate(measure);
      const h = await pg.evaluate(() => Math.ceil(document.body.getBoundingClientRect().bottom));
      await pg.setViewportSize({ width: 1068, height: h + 8 });
      await pg.screenshot({ path: j.png });
      res[i] = { png: j.png, kakure };
    }
  };
  await Promise.all([1, 2, 3, 4].map(work));
  await br.close();
  console.log(JSON.stringify(res));
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
