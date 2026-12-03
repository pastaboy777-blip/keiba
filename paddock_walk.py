#!/usr/bin/env python3
"""
paddock_walk.py — パドック（常歩）映像の軽量解析。
骨格AI(ViTPose)なし。opencvの密光学フロー(Farneback)だけで、横から撮った
歩く馬のクリップから次を推定する：

  ・上下動（バネ／トモの送り）  = 体の鉛直オシレーションの大きさ
  ・テンポ（歩/分）            = 鉛直信号の主周波数
  ・リズム規則性(0-1)          = 自己相関ピークの高さ（1に近い＝一定のリズム）
  ・頭の上下 vs 体             = 上バンドと下バンドの鉛直動の比
  ・左右ブレ                  = 水平フローの揺れ

すべて2D・単眼・画素運動からの“相対指標”であり、実測の力ではない。
カメラは据え置き・真横がベスト（パン/ズームは精度を落とす）。

依存: numpy, opencv-python（cv2）
使い方: python paddock_walk.py <video> -o report.html [--seconds 10] [--width 480]
"""
import argparse, json, html as _html, sys
import numpy as np
import cv2


# ───────────────────────── 1) 読み込み ─────────────────────────
def read_gray(path, max_seconds=10.0, target_w=480):
    """動画を先頭から max_seconds 秒ぶん、幅 target_w に縮小したグレー列で返す。"""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise SystemExit(f"開けません: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n_max = int(max_seconds * fps)
    frames = []
    while len(frames) < n_max:
        ok, f = cap.read()
        if not ok:
            break
        h, w = f.shape[:2]
        scale = target_w / float(w)
        f = cv2.resize(f, (target_w, max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
        frames.append(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY))
    cap.release()
    if len(frames) < 4:
        raise SystemExit("フレームが足りません（短すぎ/読めない）")
    return frames, float(fps)


# ───────────────────────── 2) 光学フロー → 信号 ─────────────────────────
def flow_signals(frames):
    """連続フレーム間の密光学フロー(Farneback)から、各時刻の
      vy_body: 下バンド(体)の鉛直フロー平均（+は下方向）
      vy_head: 上バンド(頭〜首)の鉛直フロー平均
      vx_all : 全体の水平フロー平均（左右ブレ用）
      energy : 動きの総量（静止/歩き出しの検出用）
    を返す。動いている画素だけで平均（背景のゼロに薄められないように）。"""
    H = frames[0].shape[0]
    head_band = slice(0, H // 3)          # 上1/3＝頭・首あたり
    body_band = slice(H // 3, H)          # 下2/3＝胴・脚
    vy_body, vy_head, vx_all, energy = [], [], [], []
    prev = frames[0]
    for cur in frames[1:]:
        flow = cv2.calcOpticalFlowFarneback(
            prev, cur, None,
            pyr_scale=0.5, levels=3, winsize=25,
            iterations=3, poly_n=5, poly_sigma=1.1, flags=0)
        fx, fy = flow[..., 0], flow[..., 1]
        # パン補正：カメラ全体の動き(中央値)を引く。パドックの追いカメラだと
        # これをしないと「流れる背景」を拾い、追われて止まってる馬を取りこぼす。
        fx = fx - np.median(fx)
        fy = fy - np.median(fy)
        mag = np.sqrt(fx * fx + fy * fy)
        moving = mag > max(0.5, np.percentile(mag, 88))  # 背景と違う動き＝馬の脚/頭
        def mean_on(arr, band):
            m = moving[band]
            a = arr[band]
            return float(a[m].mean()) if m.any() else 0.0
        vy_body.append(mean_on(fy, body_band))
        vy_head.append(mean_on(fy, head_band))
        vx_all.append(float(fx[moving].mean()) if moving.any() else 0.0)
        energy.append(float(mag.mean()))
        prev = cur
    return (np.array(vy_body), np.array(vy_head),
            np.array(vx_all), np.array(energy))


# ───────────────────────── 3) 信号解析 ─────────────────────────
def _detrend(x):
    """ゆっくりしたドリフト（カメラの流し等）を1次で除去。"""
    t = np.arange(len(x))
    if len(x) < 3:
        return x - x.mean()
    a, b = np.polyfit(t, x, 1)
    return x - (a * t + b)


def _displacement(vel, fps):
    """速度信号を積分して“変位っぽい”信号に（ドリフトは除去）。上下動の形を見る用。"""
    disp = np.cumsum(vel) / fps
    return _detrend(disp)


def tempo_and_regularity(sig, fps):
    """detrend済みの周期信号から、主周波数(Hz)・テンポ(歩/分)・規則性(0-1)を返す。
    規則性＝正規化自己相関の、1拍ぶん先での最大ピーク高さ。"""
    x = _detrend(sig.astype(float))
    if x.std() < 1e-9 or len(x) < 8:
        return {"hz": None, "tempo_per_min": None, "regularity": None}
    x = x / x.std()
    # 自己相関（正の遅延のみ）
    ac = np.correlate(x, x, mode="full")[len(x) - 1:]
    ac = ac / ac[0]
    lo = max(2, int(fps / 4.0))          # 上限4Hz
    hi = min(len(ac) - 1, int(fps / 0.4))  # 下限0.4Hz
    if hi <= lo:
        return {"hz": None, "tempo_per_min": None, "regularity": None}
    seg = ac[lo:hi]
    k = int(np.argmax(seg)) + lo
    reg = float(ac[k])                    # ピーク高さ＝規則性
    hz = fps / k
    return {"hz": round(hz, 3),
            "tempo_per_min": round(hz * 60, 1),
            "regularity": round(max(0.0, reg), 3)}


def analyze(frames, fps):
    vy_body, vy_head, vx_all, energy = flow_signals(frames)
    body_disp = _displacement(vy_body, fps)
    head_disp = _displacement(vy_head, fps)
    t = tempo_and_regularity(vy_body, fps)
    amp_body = float(np.std(body_disp))   # 上下動の大きさ（相対）
    amp_head = float(np.std(head_disp))
    sway = float(np.std(_detrend(vx_all)))  # 左右ブレ
    moving_frac = float((energy > np.percentile(energy, 20)).mean())
    return {
        "fps": round(fps, 2),
        "n_frames": len(frames),
        "tempo_per_min": t["tempo_per_min"],
        "tempo_hz": t["hz"],
        "regularity": t["regularity"],
        "bounce_body": round(amp_body, 4),     # トモの送り/上下動（相対）
        "bounce_head": round(amp_head, 4),     # 頭の上下（うなずき）
        "head_body_ratio": round(amp_head / amp_body, 2) if amp_body > 1e-6 else None,
        "lateral_sway": round(sway, 4),        # 左右ブレ（相対）
        "activity": round(moving_frac, 2),
        "_body_disp": body_disp.tolist(),      # 描画用
    }


# ───────────────────────── 4) レポート(HTML+SVG) ─────────────────────────
def _svg_wave(disp, w=820, h=150):
    if not disp:
        return ""
    x = np.array(disp); x = x - x.mean()
    m = np.max(np.abs(x)) or 1.0
    pts = []
    for i, v in enumerate(x):
        px = i / (len(x) - 1) * (w - 20) + 10
        py = h / 2 - (v / m) * (h / 2 - 12)
        pts.append(f"{px:.1f},{py:.1f}")
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="上下動の波形">'
            f'<line x1="10" y1="{h/2}" x2="{w-10}" y2="{h/2}" stroke="#2c3a31"/>'
            f'<polyline points="{" ".join(pts)}" fill="none" stroke="#3fb6a0" stroke-width="2"/>'
            f'</svg>')


def _row(label, val, unit, note):
    v = "—" if val is None else f"{val}{unit}"
    return (f'<div class="row"><div class="lb">{_html.escape(label)}</div>'
            f'<div class="vl">{v}</div><div class="nt">{_html.escape(note)}</div></div>')


def render(a, title="パドック常歩 解析"):
    reg = a["regularity"]
    reg_note = ("リズム一定＝落ち着き・歩様スムーズ" if (reg or 0) >= 0.45
                else "光学フローでは低く出がち＝参考値。歩様の精査は骨格AI(Colab)版で"
                if reg is not None else "—")
    tempo = a["tempo_per_min"]
    tempo_note = "体の上下動の周期（常歩の目安。良否の断定はしない）"
    rows = "".join([
        _row("上下動テンポ", tempo, " /分", tempo_note),
        _row("リズム規則性", reg, "", reg_note),
        _row("上下動(トモの送り)", a["bounce_body"], "", "相対値。大きいほど体を上下に使えてる傾向"),
        _row("頭の上下", a["bounce_head"], "", "常歩のうなずき（相対値）"),
        _row("頭/体 比", a["head_body_ratio"], "", "常歩は頭>体が普通。極端な差だけ注目（参考値）"),
        _row("左右ブレ", a["lateral_sway"], "", "カメラのパン残りに影響されやすい（参考値）"),
        _row("動きの割合", a["activity"], "", "1に近い＝止まらず歩き続けてた"),
    ])
    return f"""<!doctype html><meta charset="utf-8"><title>{_html.escape(title)}</title>
<style>
 body{{background:#0e1511;color:#e8efe9;font-family:'Zen Kaku Gothic New',system-ui,sans-serif;
   max-width:880px;margin:0 auto;padding:28px 18px;line-height:1.7}}
 h1{{font-size:1.4rem;margin:.2rem 0}} .sub{{color:#9db0a4;font-size:.9rem;margin:0 0 18px}}
 .wave{{background:#16201a;border:1px solid #2c3a31;border-radius:12px;padding:10px;margin:14px 0}}
 .row{{display:grid;grid-template-columns:150px 110px 1fr;gap:12px;align-items:baseline;
   border-top:1px solid #2c3a31;padding:11px 2px}}
 .lb{{color:#c9f2ef;font-weight:600}} .vl{{font-weight:700;font-size:1.2rem;color:#3fb6a0;
   font-variant-numeric:tabular-nums;text-align:right}} .nt{{color:#9db0a4;font-size:.86rem}}
 .foot{{color:#6f8278;font-size:.78rem;margin-top:18px;border-top:1px solid #2c3a31;padding-top:12px}}
</style>
<h1>{_html.escape(title)}</h1>
<p class="sub">常歩の鉛直オシレーションから推定（{a['n_frames']}フレーム / {a['fps']}fps）</p>
<div class="wave"><div style="color:#9db0a4;font-size:.82rem;margin-bottom:4px">体の上下動（波形）</div>
{_svg_wave(a['_body_disp'])}</div>
{rows}
<p class="foot">※2D単眼・画素運動からの相対指標で、実測の力ではない。カメラが動くと精度が落ちる。
気配・腹圧の最終判断は人の目と併用。骨格AI(ViTPose)版はColabで上乗せ可能。</p>
"""


# ───────────────────────── CLI ─────────────────────────
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("-o", "--out", default="paddock_report.html")
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--width", type=int, default=480)
    ap.add_argument("--title", default="パドック常歩 解析")
    args = ap.parse_args()
    frames, fps = read_gray(args.video, args.seconds, args.width)
    a = analyze(frames, fps)
    open(args.out, "w").write(render(a, args.title))
    a.pop("_body_disp", None)
    print(json.dumps(a, ensure_ascii=False, indent=2))
    print(f"\n→ {args.out}")


if __name__ == "__main__":
    main()
