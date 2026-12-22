// 4コーナーの盤面(.kboard.kyon)だけを鞍ごとに切り出す。 node scripts/shot_yon.js <html> <outdir> <prefix>
// → <outdir>/<prefix>_<R>.png (jra_kekka_zu.py --yoso --yon-only が使う)
const { chromium } = require('playwright');
(async () => {
  const [,, file, outdir, prefix] = process.argv;
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 2200, height: 900 }, deviceScaleFactor: 1 });
  await p.goto('file://' + file);
  await p.addStyleTag({ content: 'body{padding-right:80px!important;overflow:visible!important}' });
  const els = await p.$$('.race');
  for (let i = 0; i < els.length; i++) {
    const rn = await els[i].$eval('.rn', e => e.textContent.trim()).catch(() => String(i + 1));
    const k = await els[i].$('.kboard.kyon');
    if (!k) continue;
    const bb = await k.boundingBox();
    await p.screenshot({ path: `${outdir}/${prefix}_${rn}.png`, fullPage: true,
      clip: { x: Math.max(0, bb.x - 12), y: Math.max(0, bb.y - 24), width: bb.width + 60, height: bb.height + 30 } });
  }
  await b.close();
})();
