"""백테스트: 캐릭터챗 트래커 지표가 (1) 회사 공개 지표·분기 실적, (2) 주가와 얼마나 같이 움직였나.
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
D = json.load(open(sorted(glob.glob(os.path.join(BASE, 'raw', '*', 'toptoonchat.json')))[-1]))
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

E = J('data', 'e_price.json'); K = J('data', 'k_price.json'); KQ = J('data', 'idx_KOSDAQ.json'); KS = J('data', 'idx_KOSPI.json')
ew, kqw = week_close(E), week_close(KQ)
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

# ---------- 3) 주가 (엔키AX 134580, 주간)
pw = [w for w in weeks if w <= last_full]
ret = {w: lr(ew.get(w), ew.get(weeks[weeks.index(w) - 1])) for w in pw[1:]}
mret = {w: lr(kqw.get(w), kqw.get(weeks[weeks.index(w) - 1])) for w in pw[1:]}
exc = {w: (ret[w] - mret[w]) if ret.get(w) is not None and mret.get(w) is not None else None for w in ret}
price_rows = []
for r in ('KR', 'JP', 'ALL'):
    sig = {w: lr(idx[r].get(w), idx[r].get(weeks[weeks.index(w) - 1])) for w in pw[1:]}
    for k in (-2, -1, 0, 1, 2, 4):
        xs, ys = [], []
        for w in pw[1:]:
            j = weeks.index(w) + k
            if 0 <= j < len(weeks) and weeks[j] in exc: xs.append(sig[w]); ys.append(exc[weeks[j]])
        price_rows.append(stat(xs, ys, f'{r} 지수 변화 → {"같은 주" if k == 0 else f"{k}주 뒤" if k > 0 else f"{-k}주 앞"} 초과수익', reg=r, lag=k))
lvl = stat([math.log(idx['ALL'][w]) for w in pw], [math.log(ew[w]) for w in pw if w in ew][:len(pw)], '전체 활동지수 수준 vs 주가 수준(log)', reg='ALL', lag=None)
# 4주 누적 신호 → 다음 4주 초과수익 (겹치는 창, 참고)
roll = []
for i in range(4, len(pw) - 4):
    s = lr(idx['ALL'][pw[i]], idx['ALL'][pw[i - 4]]); f = sum(exc.get(pw[i + j]) or 0 for j in range(1, 5))
    roll.append((s, f))
roll_stat = stat([a for a, _ in roll], [b for _, b in roll], '전체 지수 4주 변화 → 다음 4주 초과수익 (겹치는 창)', reg='ALL', lag=4)
# 분위 비교: 지수 상승 주 vs 하락 주의 다음 주 초과수익
up = [exc[weeks[weeks.index(w) + 1]] for w in pw[1:-1] if lr(idx['ALL'][w], idx['ALL'][weeks[weeks.index(w) - 1]]) > 0 and exc.get(weeks[weeks.index(w) + 1]) is not None]
dn = [exc[weeks[weeks.index(w) + 1]] for w in pw[1:-1] if lr(idx['ALL'][w], idx['ALL'][weeks[weeks.index(w) - 1]]) <= 0 and exc.get(weeks[weeks.index(w) + 1]) is not None]
hit = dict(up_n=len(up), up_mean=sum(up) / len(up) * 100 if up else None, dn_n=len(dn), dn_mean=sum(dn) / len(dn) * 100 if dn else None)

wk_rows = [dict(w=w, kr=idx['KR'].get(w), jp=idx['JP'].get(w), all=idx['ALL'].get(w), sess=dsess['ALL'].get(w), px=ew.get(w), ret=ret.get(w), exc=exc.get(w)) for w in pw]

# ---------- 4) 키다리 (020120): 티즈 메시지·레진 조회 vs 주가 (일별, 11/23~)
kc = sqlite3.connect(os.path.join(BASE, 'k.db'))
P = lambda s: dt.datetime.fromisoformat(s)
def daily_inc(sql):
    pts = [(r[0], r[1]) for r in kc.execute(sql)]; out = {}
    for (a, va), (b, vb) in zip(pts[:-1], pts[1:]):
        h = (P(b) - P(a)).total_seconds() / 3600
        if h >= 18 and va is not None and vb is not None: out[b[:10].replace('-', '')] = (vb - va) * 24 / h
    return out
def teaz_inc():  # 캐릭터별 증가분만 합산(누적이 줄면 0)
    rows = {}
    for ts, k, v in kc.execute('select ts,char_id,messages from teaz order by ts'): rows.setdefault(ts, {})[k] = v
    ts = sorted(rows); out = {}
    for a, b in zip(ts[:-1], ts[1:]):
        h = (P(b) - P(a)).total_seconds() / 3600
        if h >= 18: out[b[:10].replace('-', '')] = sum(max(0, (rows[b][k] or 0) - (rows[a].get(k) or 0)) for k in rows[b] if k in rows[a]) * 24 / h
    return out
teaz = teaz_inc()
lzkr = daily_inc("select ts,sum(views) from lezhin where country='kr' group by ts order by ts")
kd = {d: c for d, c in zip(K['d'], K['c'])}; ksd = {d: c for d, c in zip(KS['d'], KS['c'])}; kds = sorted(kd)
kret = {d: lr(kd[d], kd[kds[i - 1]]) - (lr(ksd.get(d), ksd.get(kds[i - 1])) or 0) for i, d in enumerate(kds) if i and lr(kd[d], kd[kds[i - 1]]) is not None}
def nxt(d):
    later = [x for x in kds if x > d]; return later[0] if later else None
kid = [stat([v for d, v in sorted(teaz.items()) if nxt(d) in kret],
            [kret[nxt(d)] for d, v in sorted(teaz.items()) if nxt(d) in kret], '티즈 하루 메시지 → 다음 거래일 초과수익(vs KOSPI)'),
       stat([v for d, v in sorted(lzkr.items()) if nxt(d) in kret], [kret[nxt(d)] for d, v in sorted(lzkr.items()) if nxt(d) in kret], '레진 KR Top100 하루 조회 → 다음 거래일 초과수익')]

out = dict(generated=dt.datetime.now().strftime('%Y-%m-%d %H:%M'), weeks=[weeks[0], last_full], n_weeks=len(pw),
           validity=valid, monthly=monthly, month_moves=month_moves, fund_corr=fund_corr, quarter=Q, quarter_moves=quarter_moves,
           beta_chat=beta_chat, q4=q4, price=price_rows, level=lvl, roll=roll_stat, hit=hit, weekly=wk_rows, kidari=kid,
           kidari_n=dict(teaz=len(teaz), lezhin=len(lzkr), first=min(teaz) if teaz else None))
json.dump(out, open(os.path.join(BASE, 'data', 'backtest.json'), 'w'), ensure_ascii=False, indent=1)

f = lambda v, d=2: '—' if v is None else f'{v:.{d}f}'
print('weeks', weeks[0], '→', last_full, 'n', len(pw))
for s in valid + fund_corr + [lvl, roll_stat] + kid: print(f"{s['label']:<48} n={s['n']:>2} r={f(s['r'])} rho={f(s['rho'])} p={f(s['p'],3)}")
for s in price_rows: print(f"{s['label']:<32} n={s['n']:>2} r={f(s['r'])} rho={f(s['rho'])} p={f(s['p'],3)}")
for x in month_moves + quarter_moves: print(x)
print('beta', beta_chat, 'q4', q4, 'hit', hit)
