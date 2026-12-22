// jra_dasu.py 用の撮影。鞍ごとの全体(.race)と、盤面だけ(.kboard に見出し帯を付けたもの)を、要素の座標から直接撮る。
// usage: node shot_dasu.js jobs.json
//   jobs = [{html, sagenaiNashi, shots: [{race: 11, men: "zen"|"1kaku"|"4kaku", title, path}]}]
const fs = require('fs');
const { chromium } = require('playwright');
(async () => {
  const jobs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const b = await chromium.launch();
  try {
    for (const job of jobs) {
      const p = await b.newPage({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 1 });
      await p.goto('file://' + job.html);
      // 「穴 下げない」の札は場所を残して見えなくする(ほかの札の位置は動かない)
      if (job.sagenaiNashi) await p.addStyleTag({ content: '.kh .kana{visibility:hidden}' });
      const byR = {};
      for (const el of await p.$$('.race')) {
        byR[(await el.$eval('.rn', e => e.textContent.trim())).replace(/R$/, '')] = el;
      }
      for (const s of job.shots) {
        const race = byR[String(s.race)];
        if (!race) throw new Error(`${s.race}R が ${job.html} にありません`);
        if (s.men === 'zen') { await race.screenshot({ path: s.path }); continue; }
        const board = await race.$(s.men === '4kaku' ? '.kboard.kyon' : '.kboard:not(.kyon)');
        if (!board) throw new Error(`${s.race}R の ${s.men} の盤面がありません`);
        // 見出し帯は撮るときだけ盤面の先頭に差し込み、撮ったら外す
        const bar = await board.evaluateHandle((el, t) => {
          const d = document.createElement('div');
          d.textContent = t;
          d.style.cssText = 'font-size:30px;font-weight:800;line-height:1.35;color:#f2f2f4;padding:4px 0 10px';
          el.prepend(d);
          el.style.paddingBottom = '24px';   // 盤面の下にはみ出す「外」「内」の字が切れないように
          for (const o of el.parentElement.children) if (o !== el) o.style.visibility = 'hidden';   // 隣の盤面の字が写り込まないように
          return d;
        }, s.title);
        const r = await board.evaluate(el => {
          const q = el.getBoundingClientRect(), w = el.closest('.race').getBoundingClientRect();
          return { x: w.left + scrollX, y: q.top + scrollY - 6, width: w.width, height: q.height + 6 };
        });
        await p.screenshot({ path: s.path, clip: r, fullPage: true });
        await bar.evaluate(d => {
          const el = d.parentElement;
          el.style.paddingBottom = '';
          for (const o of el.parentElement.children) o.style.visibility = '';
          d.remove();
        });
      }
      await p.close();
    }
  } finally {
    await b.close();
  }
})().catch(e => { console.error(String(e)); process.exit(1); });
