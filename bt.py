"""백테스트: 캐릭터챗 트래커 지표가 회사 공개 지표·분기 매출과 얼마나 같이 움직였나 (엔키AX 탑툰챗, 키다리 레진·티즈).
출력 data/backtest.json. 상관 p값은 순열검정(2만 회, 양측). 표본이 작으면 결론 대신 '표본 부족'으로 표시."""
import json, os, glob, math, random, sqlite3, datetime as dt
BASE = os.path.dirname(os.path.abspath(__file__))
J = lambda *p: json.load(open(os.path.join(BASE, *p), encoding='utf-8'))
random.seed(7)


def pearson(x, y):
    n = len(x)
    if n < 3: return None
    mx, my = sum(x) / n, sum(y) / n
    sx = math.sqrt(sum((a - mx) ** 2 for a in x)); sy = math.sqrt(sum((b - my) ** 2 for b in y))
    return None if sx == 0 or sy == 0 else sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy)


def rank(v):
    o = sorted(range(len(v)), key=lambda i: v[i]); r = [0] * len(v); i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[o[j + 1]] == v[o[i]]: j += 1
        for k in range(i, j + 1): r[o[k]] = (i + j) / 2
        i = j + 1
    return r


def ptest(x, y, n_perm=20000):
    r = pearson(x, y)
    if r is None: return None
    y2 = list(y); hit = 0
    for _ in range(n_perm):
        random.shuffle(y2); rr = pearson(x, y2)
        if rr is not None and abs(rr) >= abs(r) - 1e-12: hit += 1
    return (hit + 1) / (n_perm + 1)


def stat(x, y, label, **kw):
    pr = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
    xs, ys = [a for a, _ in pr], [b for _, b in pr]
    r = pearson(xs, ys) if len(xs) >= 3 else None
    out = dict(label=label, n=len(xs), r=r, rho=pearson(rank(xs), rank(ys)) if len(xs) >= 3 else None,
               p=ptest(xs, ys) if len(xs) >= 5 else None, **kw)
    out['r2'] = r * r if r is not None else None
    return out


def week_of(d):  # 'YYYYMMDD' or 'YYYY-MM-DD' → 'YYYY-WW' (ISO)
    d = d.replace('-', ''); y, w, _ = dt.date(int(d[:4]), int(d[4:6]), int(d[6:8])).isocalendar()
    return f'{y}-{w:02d}'


def week_close(px):
    out = {}
    for d, c in zip(px['d'], px['c']): out[week_of(d)] = c  # 주 마지막 거래일 종가
    return out


def lr(a, b):
    return math.log(a / b) if a and b and a > 0 and b > 0 else None


# ---------- 입력
_raw = sorted(glob.glob(os.path.join(BASE, 'raw', '*', 'toptoonchat.json')))
if not _raw:
    print('bt: raw/*/toptoonchat.json 없음 → 직전 backtest.json 유지'); raise SystemExit(0)
D = json.load(open(_raw[-1]))
W = D['weekly']; REG = ['KR', 'JP', 'TW', 'GLOBAL']
weeks = sorted({x['p'] for r in REG for x in W.get(r, [])})
idx = {r: {x['p']: x['score'] for x in W.get(r, [])} for r in REG}
for r in REG:  # 중간 빠진 주(GLOBAL W44)는 앞뒤 평균
    ks = sorted(idx[r])
    for w in weeks:
        if ks and ks[0] < w < ks[-1] and w not in idx[r]:
            i = weeks.index(w); idx[r][w] = (idx[r].get(weeks[i - 1], 0) + idx[r].get(weeks[i + 1], 0)) / 2
idx['ALL'] = {w: sum(idx[r].get(w, 0) for r in REG) for w in weeks}
last_full = max(w for w in weeks if all(w in idx[r] for r in ('KR', 'JP')))

# 일별 세션 → 주간 합 (완결 주만)
A = D['agg'][D['meta']['main']]; dsess = {}
for r in REG + ['ALL']:
    g = {}
    for d, v in zip(D['dates'], A[r]['dS']):
        if v is not None: g.setdefault(week_of(d), []).append(v)
    dsess[r] = {w: sum(v) / len(v) * 7 for w, v in g.items() if len(v) >= 5}

EF = J('data', 'e_finance.json')

# ---------- 1) 지수 검증: 주간 활동지수 vs 일별 세션 주간 합
common = [w for w in weeks if w in dsess['KR'] and w <= last_full]
valid = [stat([idx[r][w] for w in common], [dsess[r][w] for w in common], f'{r} 활동지수 vs 세션(주간 합, 수준)') for r in ('KR', 'JP', 'ALL')]
cw = [w for w in common if weeks.index(w) > 0 and weeks[weeks.index(w) - 1] in dsess['KR']]
valid += [stat([lr(idx[r][w], idx[r][weeks[weeks.index(w) - 1]]) for w in cw], [lr(dsess[r][w], dsess[r][weeks[weeks.index(w) - 1]]) for w in cw], f'{r} 활동지수 vs 세션(주간 변화율)') for r in ('KR', 'ALL')]

# ---------- 2) 회사 공개 지표·실적
def month_avg(r, m):  # 목요일이 그 달에 속한 주
    v = [idx[r][w] for w in weeks if w in idx[r] and dt.date.fromisocalendar(int(w[:4]), int(w[5:]), 4).strftime('%Y-%m') == m]
    return sum(v) / len(v) if v else None


def q_avg(r, q):
    lo, hi = {'2Q26': (14, 26), '3Q26': (27, 39), '4Q26': (40, 52)}[q]
    v = [idx[r][w] for w in weeks if w in idx[r] and lo <= int(w[5:]) <= hi and w <= last_full]
    return (sum(v) / len(v) if v else None), len(v)


kp = EF['kpi']; turns = dict(kp['turns']); mau = dict(kp['mau'])
monthly = []
for m in ('2026-04', '2026-05', '2026-06', '2026-07', '2026-08', '2026-09', '2026-10', '2026-11'):
    monthly.append(dict(m=m, kr=month_avg('KR', m), all=month_avg('ALL', m), turns=turns.get(m), mau=mau.get(m)))
mm = [x for x in monthly if x['turns']]
fund_corr = [stat([x['kr'] for x in mm], [x['turns'] for x in mm], '월 KR 활동지수 vs 월간 채팅 이용량 (6·8·9월)'),
             stat([x['all'] for x in mm], [x['turns'] for x in mm], '월 전체 활동지수 vs 월간 채팅 이용량 (6·8·9월)')]
g = lambda a, b: (a / b - 1) * 100 if a and b else None
m6, m8, m9 = (next(x for x in monthly if x['m'] == m) for m in ('2026-06', '2026-08', '2026-09'))
month_moves = [
    dict(item='6월 → 9월', idx_kr=g(m9['kr'], m6['kr']), idx_all=g(m9['all'], m6['all']), co=g(turns['2026-09'], turns['2026-06']), co_l='월간 채팅 이용량'),
    dict(item='8월 → 9월', idx_kr=g(m9['kr'], m8['kr']), idx_all=g(m9['all'], m8['all']), co=g(turns['2026-09'], turns['2026-08']), co_l='월간 채팅 이용량'),
    dict(item='6월 → 9월', idx_kr=g(m9['kr'], m6['kr']), idx_all=g(m9['all'], m6['all']), co=g(mau['2026-09'], mau['2026-06']), co_l='방문 MAU')]
Q = {q: {r: q_avg(r, q) for r in ('KR', 'JP', 'ALL')} for q in ('2Q26', '3Q26', '4Q26')}
qi = EF['Q'].index
quarter_moves = [
    dict(item='국내 탑툰챗 매출', idx=g(Q['3Q26']['KR'][0], Q['2Q26']['KR'][0]), co=g(EF['chat'][qi('3Q26')], EF['chat'][qi('2Q26')]), note='3Q26 챗 매출은 한양 23%로 계산한 값'),
    dict(item='국내 매출', idx=g(Q['3Q26']['KR'][0], Q['2Q26']['KR'][0]), co=g(EF['dom'][qi('3Q26')], EF['dom'][qi('2Q26')]), note='웹툰 포함'),
    dict(item='일본 법인 매출', idx=g(Q['3Q26']['JP'][0], Q['2Q26']['JP'][0]), co=g(EF['jp'][qi('3Q26')], EF['jp'][qi('2Q26')]), note=f"JP 지수 2Q는 {Q['2Q26']['JP'][1]}주(5월 말 출시)만"),
    dict(item='연결 매출', idx=g(Q['3Q26']['ALL'][0], Q['2Q26']['ALL'][0]), co=g(EF['rev'][qi('3Q26')], EF['rev'][qi('2Q26')]), note='')]
beta_chat = quarter_moves[0]['co'] / quarter_moves[0]['idx'] if quarter_moves[0]['idx'] else None
q4 = dict(kr=g(Q['4Q26']['KR'][0], Q['3Q26']['KR'][0]), jp=g(Q['4Q26']['JP'][0], Q['3Q26']['JP'][0]), all=g(Q['4Q26']['ALL'][0], Q['3Q26']['ALL'][0]), weeks=Q['4Q26']['KR'][1])
q4['chat_implied'] = EF['chat'][qi('3Q26')] * (1 + beta_chat * q4['kr'] / 100) if beta_chat is not None else None
q4['jp_implied'] = EF['jp'][qi('3Q26')] * (1 + (quarter_moves[2]['co'] / quarter_moves[2]['idx']) * q4['jp'] / 100) if quarter_moves[2]['idx'] else None
# 3Q 챗 매출 가정 민감도: 한양 '국내 매출의 약 23%'(24.1억) vs '월 10억 수준' × 3(30억)
chat3_alt = EF['kpi']['chat_monthly'] * 3
beta_alt = g(chat3_alt, EF['chat'][qi('2Q26')]) / quarter_moves[0]['idx'] if quarter_moves[0]['idx'] else None
q4['chat3_alt'] = chat3_alt; q4['beta_alt'] = beta_alt
q4['chat_implied_alt'] = chat3_alt * (1 + beta_alt * q4['kr'] / 100) if beta_alt is not None else None

# ---------- 3) 키다리 레진 KR: Wayback 월별 스냅샷(2025-10~) + 트래커(11/23~) → 분기 '하루 조회'
kc = sqlite3.connect(os.path.join(BASE, 'k.db'))
P = lambda s: dt.datetime.fromisoformat(s)
snaps = {d: {k: (v['v'], v['s']) for k, v in o.items()} for d, o in J('data', 'lezhin_hist.json').items()}
src = {d: 'archive' for d in snaps}
live = {}
for ts, cid, v, sb in kc.execute("select ts,content_id,views,subs from lezhin where country='kr' order by ts"):
    live.setdefault(ts[:10].replace('-', ''), {})[cid] = (v, sb)
for d, o in live.items(): snaps.setdefault(d, o); src.setdefault(d, 'tracker')
ds_ = sorted(snaps); kept = [ds_[0]]
for d in ds_[1:]:  # 7일 이상 떨어진 스냅샷만 이어서 구간을 만든다 (실시간 랭킹은 하루 사이 절반이 바뀜)
    if (dt.date(int(d[:4]), int(d[4:6]), int(d[6:])) - dt.date(int(kept[-1][:4]), int(kept[-1][4:6]), int(kept[-1][6:]))).days >= 7: kept.append(d)
D8 = lambda d: dt.date(int(d[:4]), int(d[4:6]), int(d[6:]))
intervals = []
for a, b in zip(kept[:-1], kept[1:]):
    com = [k for k in snaps[b] if k in snaps[a] and snaps[b][k][0] >= snaps[a][k][0]]
    days = (D8(b) - D8(a)).days
    if len(com) < 10: continue
    dv = sum(snaps[b][k][0] - snaps[a][k][0] for k in com) / days / len(com) * 100
    dsb = [snaps[b][k][1] - snaps[a][k][1] for k in com if snaps[b][k][1] is not None and snaps[a][k][1] is not None]
    intervals.append(dict(a=a, b=b, days=days, n=len(com), views=dv, subs=sum(dsb) / days / len(dsb) * 100 if dsb else None, src=src[b]))
def qkey(d): return f'{(d.month - 1) // 3 + 1}Q{str(d.year)[2:]}'
def q_range(q):
    n, y = int(q[0]), 2000 + int(q[2:]); s0 = dt.date(y, 3 * n - 2, 1); e0 = dt.date(y + (n == 4), 1 if n == 4 else 3 * n + 1, 1)
    return s0, e0
lz_q = {}
for q in ('4Q25', '1Q26', '2Q26', '3Q26', '4Q26'):
    s0, e0 = q_range(q); w = vv = ss = 0
    for it in intervals:
        ov = (min(e0, D8(it['b'])) - max(s0, D8(it['a']))).days
        if ov > 0: w += ov; vv += it['views'] * ov; ss += (it['subs'] or 0) * ov
    if w: lz_q[q] = dict(views=vv / w, subs=ss / w, days=w)
KF = J('data', 'k_finance.json'); KQ = KF['fs']['Q']; KR = KF['fs']['IS']['매출액']; SQ = KF['seg']['Q']; WT = KF['seg']['rev']['웹툰']
kid_q = []
for q in ('4Q25', '1Q26', '2Q26', '3Q26', '4Q26'):
    x = lz_q.get(q, {})
    kid_q.append(dict(q=q, views=x.get('views'), subs=x.get('subs'), days=x.get('days'),
                      webtoon=WT[SQ.index(q)] if q in SQ else None, rev=KR[KQ.index(q)] if q in KQ else None))
qq = [x for x in kid_q if x['views'] is not None and x['webtoon'] is not None]
kid_moves = [dict(item=f"{a['q']} → {b['q']}", views=g(b['views'], a['views']), subs=g(b['subs'], a['subs']), webtoon=g(b['webtoon'], a['webtoon']), rev=g(b['rev'], a['rev']))
             for a, b in zip(qq[:-1], qq[1:])]
kid_stats = [stat([x['views'] for x in qq], [x['webtoon'] for x in qq], '레진 KR 하루 조회(분기) vs 웹툰 매출'),
             stat([x['subs'] for x in qq], [x['webtoon'] for x in qq], '레진 KR 하루 구독 순증(분기) vs 웹툰 매출'),
             stat([m['views'] for m in kid_moves], [m['webtoon'] for m in kid_moves], '조회 QoQ vs 웹툰 매출 QoQ')]
dir_hit = sum(1 for m in kid_moves if m['views'] is not None and m['webtoon'] is not None and (m['views'] > 0) == (m['webtoon'] > 0))
lz_now = kid_q[-1]
m0 = kid_moves[-1] if kid_moves else None
kid_el = m0['webtoon'] / m0['views'] if m0 and m0['views'] else None
q3 = next(x for x in kid_q if x['q'] == '3Q26')
kid_q4 = dict(views=g(lz_now['views'], q3['views']), el=kid_el, days=lz_now['days'])
kid_q4['webtoon_implied'] = q3['webtoon'] * (1 + kid_el * kid_q4['views'] / 100) if kid_el is not None and kid_q4['views'] is not None else None

# ---------- 4) 키다리 티즈: 4Q26 사전 추정 (실적 나오면 대조)
def teaz_paths():
    rows = {}
    for ts, k, v in kc.execute('select ts,char_id,messages from teaz order by ts'): rows.setdefault(ts, {})[k] = v
    ts = sorted(rows); acc = sum(v or 0 for v in rows[ts[0]].values()); path = [(ts[0], acc)]
    for a, b in zip(ts[:-1], ts[1:]):
        acc += sum(max(0, (rows[b][k] or 0) - (rows[a][k] or 0)) if k in rows[a] else (rows[b][k] or 0) for k in rows[b]); path.append((b, acc))  # 새 캐릭터는 첫 값 전체를 더함
    return path
tp = teaz_paths(); t_last = P(tp[-1][0]); t7 = next((p for p in reversed(tp[:-1]) if (t_last - P(p[0])).days >= 6), tp[0])
rate7 = (tp[-1][1] - t7[1]) / ((t_last - P(t7[0])).total_seconds() / 86400)
left = (dt.datetime(2027, 1, 1) - t_last).total_seconds() / 86400
q4_msgs = tp[-1][1] + rate7 * left   # 10/19 출시 → 12/31, 지금 7일 속도 유지 가정
teaz = dict(launch='2026-10-19', cum=tp[-1][1], cum_at=tp[-1][0], rate7=rate7, q4_msgs=q4_msgs,
            rev_cap=[q4_msgs * w / 1e8 for w in (40, 50)], rev_base=q4_msgs * 50 * 0.6 * 0.44 / 1e8,
            annual_now=rate7 * 365 * 50 / 1e8, guide27=165, n_days=len(tp))

wk_rows = [dict(w=w, kr=idx['KR'].get(w), jp=idx['JP'].get(w), all=idx['ALL'].get(w), sess=dsess['ALL'].get(w)) for w in weeks if w <= last_full]
out = dict(generated=dt.datetime.now().strftime('%Y-%m-%d %H:%M'), weeks=[weeks[0], last_full], n_weeks=len(wk_rows),
           validity=valid, monthly=monthly, month_moves=month_moves, fund_corr=fund_corr, quarter=Q, quarter_moves=quarter_moves,
           beta_chat=beta_chat, q4=q4, weekly=wk_rows,
           kid=dict(snaps=[dict(d=d, n=len(snaps[d]), src=src[d]) for d in ds_], intervals=intervals, quarters=kid_q, moves=kid_moves,
                    stats=kid_stats, dir_hit=dir_hit, q4=kid_q4, n_moves=len(kid_moves), archive_n=sum(1 for d in src if src[d] == 'archive'), first=ds_[0]),
           teaz=teaz)
json.dump(out, open(os.path.join(BASE, 'data', 'backtest.json'), 'w'), ensure_ascii=False, indent=1)

f = lambda v, d=2: '—' if v is None else f'{v:.{d}f}'
print('weeks', weeks[0], '→', last_full)
for s in valid + fund_corr + kid_stats: print(f"{s['label']:<40} n={s['n']:>2} r={f(s['r'])} rho={f(s['rho'])} p={f(s['p'],3)}")
for x in quarter_moves: print(x)
print('beta', beta_chat, 'q4', {k: round(v, 2) if isinstance(v, float) else v for k, v in q4.items()})
for it in intervals: print('iv', it['a'], it['b'], it['days'], it['n'], round(it['views']), round(it['subs'] or 0), it['src'])
for x in kid_q: print(x)
for m in kid_moves: print(m)
print('kid_q4', kid_q4)
print('teaz', {k: (round(v, 2) if isinstance(v, float) else v) for k, v in teaz.items()})
