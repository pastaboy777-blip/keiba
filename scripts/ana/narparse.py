# -*- coding: utf-8 -*-
"""地方競馬全国協会（NAR）の「競走成績」頁を読む。
楽天が緊急メンテ（503）で読めないため、主催者側の頁を1次情報にした。
※ scripts/ 以下は1バイトも触っていない。
  ルール170（括弧＝同位）・ルール169（900mは向正面が最初の地点）をそのまま守る。
"""
import re, json, os, glob

TAG = re.compile(r'<[^>]+>')
WS = re.compile(r'\s+')


def txt(s):
    return WS.sub(' ', TAG.sub(' ', s)).strip()


def cell(row, cls):
    m = re.search(r'<td class="%s[^"]*"[^>]*>(.*?)</td>' % cls, row, re.S)
    return txt(m.group(1)) if m else None


def num(s, cast=float):
    if not s:
        return None
    m = re.search(r'-?\d+(?:\.\d+)?', s.replace(',', ''))
    return cast(m.group(0)) if m else None


def seq(raw):
    """'12 , 4 , ( 1 , 11 ) , 8 - 2' -> [[12],[4],[1,11],[8],[2]]  括弧＝同位"""
    out, buf, grp = [], '', None
    for ch in raw:
        if ch.isdigit():
            buf += ch
            continue
        if buf:
            (grp if grp is not None else out).append([int(buf)] if grp is None else int(buf))
            buf = ''
        if ch == '(':
            grp = []
        elif ch == ')':
            if grp:
                out.append(grp)
            grp = None
    if buf:
        (grp if grp is not None else out).append([int(buf)] if grp is None else int(buf))
    if grp:
        out.append(grp)
    return [g if isinstance(g, list) else [g] for g in out]


def pos_of(sq, ub):
    """括弧＝同位。(7,9),4 なら 7->1位 9->1位 4->3位（ルール170）"""
    p = 1
    for g in sq:
        if ub in g:
            return p
        p += len(g)
    return None


def flat(sq):
    return [u for g in sq for u in g]


def parse(path, R):
    h = open(path, encoding='utf-8', errors='replace').read()
    t = txt(h)

    v = {'R': R, 'src': os.path.basename(path)}
    m = re.search(r'(ダート|芝)\s*(\d+)ｍ（(左|右)）', t)
    v['surface'], v['dist'] = (m.group(1), int(m.group(2))) if m else (None, None)
    m = re.search(r'天候：(\S+?)\s*馬場：(\S+?)\s', t + ' ')
    v['tenko'], v['baba'] = (m.group(1), m.group(2)) if m else (None, None)
    m = re.search(r'第\d+競走\s*競走成績\s*(.*?)\s*(?:ダート|芝)\s*\d+ｍ', t)
    v['cls'] = m.group(1) if m else None

    # ---- 着順表 ----
    horses = {}
    for row in re.findall(r'<tr class="tBorder">.*?</tr>', h, re.S):
        ub = num(cell(row, 'c'), int)
        if ub is None:
            continue
        ch = cell(row, 'a')
        wm = cell(row, 'j') or ''
        mw = re.match(r'(\d+)\s*\(([-+]?\d+)\)', wm)
        horses[ub] = {
            'ub': ub,
            'waku': num(cell(row, 'b'), int),
            'name': cell(row, 'd'),
            'belong': cell(row, 'e'),
            'sexage': cell(row, 'f'),
            'kin': num(cell(row, 'g')),
            'jk': (cell(row, 'h') or '').split('（')[0].strip(),
            'trainer': cell(row, 'i'),
            'w': int(mw.group(1)) if mw else None,
            'dw': int(mw.group(2)) if mw else None,
            't': cell(row, 'k'),
            'sa': cell(row, 'l'),
            'agari': num(cell(row, 'm')),
            'tsuka_col': cell(row, 'n'),
            'nin': num(cell(row, 'o'), int),
            'odds': num(cell(row, 'p')),
            'chaku': int(ch) if (ch or '').isdigit() else None,
            'chaku_raw': ch,
        }
    v['horses'] = horses

    # ---- コーナー通過順（向正面も拾う＝ルール169） ----
    ca = []
    m = re.search(r'全馬コーナー通過順(.*?)</table>', h, re.S)
    if m:
        for row in re.findall(r'<tr>(.*?)</tr>', m.group(1), re.S):
            tds = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
            if len(tds) >= 2:
                lab, raw = txt(tds[0]), txt(tds[1])
                if lab and raw:
                    ca.append({'kaku': lab, 'raw': raw, 'seq': seq(raw)})
    v['corner_all'] = ca
    v['kaku_names'] = [c['kaku'] for c in ca]

    sq1 = ca[0]['seq'] if ca else None
    sq4 = ca[-1]['seq'] if ca else None
    ca_k = [c for c in ca if '角' in c['kaku']]          # 「◯角」だけの版（比較用）
    sq1k = ca_k[0]['seq'] if ca_k else None
    for x in horses.values():
        x['tsuka_all'] = [pos_of(c['seq'], x['ub']) for c in ca]
        x['c1_all'] = pos_of(sq1, x['ub']) if sq1 else None
        x['c4_all'] = pos_of(sq4, x['ub']) if sq4 else None
        x['c1_kaku'] = pos_of(sq1k, x['ub']) if sq1k else None

    # ---- ラップ ----
    m = re.search(r'ハロンタイム(.*?)(?:通過タイム|</table>)', h, re.S)
    v['lap'] = [float(x) for x in re.findall(r'\d+\.\d', txt(m.group(1)))] if m else []
    m = re.search(r'上がりタイム\s*</[^>]+>\s*</td>(.*?)</tr>', h, re.S)
    v['agari_race'] = [float(x) for x in re.findall(r'\d+\.\d', txt(m.group(1)))] if m else []

    # ---- 払戻金（<td class="title" rowspan=N> が式別、以降の行が組番/金額/人気）----
    pay, cur = {}, None
    for row in re.findall(r'<tr>(.*?)</tr>', h, re.S):
        if 'refundMoney' not in row:
            continue
        mt = re.search(r'<td class="title"[^>]*>(.*?)</td>', row, re.S)
        if mt:
            cur = txt(mt.group(1))
        mm = re.search(r'<td class="refundMoney"[^>]*>\s*([\d,]+)円', row, re.S)
        if not (cur and mm):
            continue
        tds = re.findall(r'<td class="[adb][^"]*"[^>]*>(.*?)</td>', row, re.S)
        combo = txt(tds[0]) if tds else None
        mn = re.search(r'<td class="c"[^>]*>\s*(\d+)人気', row, re.S)
        pay.setdefault(cur, []).append({
            'combo': combo, 'yen': int(mm.group(1).replace(',', '')),
            'ninki': int(mn.group(1)) if mn else None})
    v['pay'] = pay
    return v


if __name__ == '__main__':
    races = {}
    for R in range(1, 13):
        races[str(R)] = parse('/root/kawa/nar1217/n%02d.html' % R, R)
    json.dump(races, open('/root/kawa/res1217.json', 'w'), ensure_ascii=False, indent=1)
    for R in range(1, 13):
        v = races[str(R)]
        fin = [x for x in v['horses'].values() if x['chaku']]
        nn = sum(1 for x in v['horses'].values() if x['nin'])
        san = v['pay'].get('三連単', [{}])[0].get('yen')
        print('%2dR %4dm %s/%s %-14s 出%2d 完%2d 人気%2d 角:%-16s lap%d 3連単%s' % (
            v['R'], v['dist'], v['tenko'], v['baba'], (v['cls'] or '')[:14],
            len(v['horses']), len(fin), nn, '/'.join(v['kaku_names']), len(v['lap']),
            '{:,}'.format(san) if san else '?'))
