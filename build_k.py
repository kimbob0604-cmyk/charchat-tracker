"""[키다리] k.db + data/k_*.json + raw/ → payload"""
import sqlite3, os, json, glob, datetime as dt

BASE = os.path.dirname(os.path.abspath(__file__))
c = sqlite3.connect(os.path.join(BASE, 'k.db'))
KST = dt.timezone(dt.timedelta(hours=9))
LAUNCH = dt.date(2026, 10, 19)


def P(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')).replace(tzinfo=None)


def tslist(sql, args=()):
    return [r[0] for r in c.execute(sql, args)]


def prev_ts(ts, hours):
    last = P(ts[-1])
    for t in reversed(ts[:-1]):
        if (last - P(t)).total_seconds() / 3600 >= hours:
            return t
    return None


def hrs(a, b):
    return (P(b) - P(a)).total_seconds() / 3600


def latest_raw(name):
    f = sorted(glob.glob(os.path.join(BASE, 'raw', '*', name)))
    return json.load(open(f[-1])) if f else None


# ---------- 티즈
tz = tslist('select distinct ts from teaz order by ts')
T = {}
for r in c.execute('select ts,char_id,name,genre,work_id,created,messages,likes from teaz'):
    T.setdefault(r[0], {})[r[1]] = r
last = tz[-1]; p1 = prev_ts(tz, 6); p7 = prev_ts(tz, 24 * 6.5)
raw_t = {x['id']: x for x in (latest_raw('teaz.json') or [])}
lz_kr_raw = latest_raw('lezhin_kr.json') or {'data': []}
alias_rank = {x.get('alias'): x.get('currentRank') for x in lz_kr_raw['data']}
chars = []
for k, r in T[last].items():
    x = raw_t.get(k, {})
    pub = max(P(r[5]).date() if r[5] else LAUNCH, LAUNCH)
    age = max((P(last).date() - pub).days, 1)
    links = x.get('platform_links') or []
    lz_alias = next((l['url'].rstrip('/').split('/')[-1] for l in links if l.get('platform') == 'lezhin'), None)
    chars.append(dict(
        id=k, name=r[2], genre=r[3], msgs=r[6], likes=r[7], pub=str(pub), age=age, avg=r[6] / age,
        d1=(r[6] - T[p1][k][6]) * 24 / hrs(p1, last) if p1 and k in T[p1] else None,
        d7=(r[6] - T[p7][k][6]) if p7 and k in T[p7] else None,
        img=(x.get('avatar_url') or '').replace('portrait-960', 'portrait-640') or None,
        tagline=x.get('tagline'), work=x.get('source_work_title'), platform=x.get('source_platform'),
        lz_rank=alias_rank.get(lz_alias), url=f"https://myteaz.io/chat/r/{x.get('room_public_id')}" if x.get('room_public_id') else None))
# 누적이 줄어든 캐릭터(플랫폼 재집계, 예: 12/02 권희서 40,752→31,100)는 증분 0으로 보고 '조정 누적'을 만든다
def adj_path(pts):
    out = []; acc = None; prev = None
    for t, v in pts:
        if v is None: continue
        acc = v if acc is None else acc + max(0, v - prev); prev = v; out.append((t, acc))
    return out
adj = {k: dict(adj_path([(t, T[t][k][6]) for t in tz if k in T[t]])) for k in T[last]}
for ch in chars:  # 누적이 줄어든(재집계) 캐릭터의 음수 증분은 비움
    if ch['d1'] is not None and ch['d1'] < 0: ch['d1'] = None; ch['reset'] = True
    if ch['d7'] is not None and ch['d7'] < 0: ch['d7'] = None; ch['reset'] = True
series = [(t, sum(adj[k].get(t, 0) for k in adj if t in adj[k]) + sum((T[t][k][6] or 0) for k in T[t] if k not in adj)) for t in tz]
top_ids = sorted(T[last], key=lambda k: -(T[last][k][6] or 0))[:5]
top = [dict(name=T[last][k][2], series=sorted(adj[k].items())) for k in top_ids]
daily = [(b[0], (b[1] - a[1]) * 24 / hrs(a[0], b[0])) for a, b in zip(series[:-1], series[1:]) if hrs(a[0], b[0]) >= 6]
cum = series[-1][1]; days = (P(last).date() - LAUNCH).days
basis = daily[-1][1] if daily else cum / days
# 공개일 기준 누적 경로(추정): 캐릭터별 공개일부터 일정 속도 가정 → 출시 후 누적 곡선 재구성
recon = []
d0 = LAUNCH
while d0 <= P(last).date():
    recon.append((str(d0), sum(ch['msgs'] * min(max((d0 - dt.date.fromisoformat(ch['pub'])).days, 0) / ch['age'], 1) for ch in chars)))
    d0 += dt.timedelta(days=1)


# ---------- 레진 KR/US
def lezhin(cc):
    ts = tslist('select distinct ts from lezhin where country=? order by ts', (cc,))
    D = {}
    for r in c.execute('select ts,content_id,title,genre,rank,views,subs from lezhin where country=?', (cc,)):
        D.setdefault(r[0], {})[r[1]] = r
    lt = ts[-1]; p = prev_ts(ts, 6); h = hrs(p, lt) if p else None
    raw = latest_raw(f'lezhin_{cc}.json') or {'data': []}
    alias = {str(x['id']): x.get('alias') for x in raw['data']}
    items = []
    for k, r in D[lt].items():
        pr = D[p].get(k) if p else None
        items.append(dict(id=k, title=r[2], genre=r[3], rank=r[4], views=r[5], subs=r[6],
                          dv=(r[5] - pr[5]) * 24 / h if pr else None, ds=(r[6] - pr[6]) * 24 / h if pr else None,
                          drank=(pr[4] - r[4]) if pr else None,
                          img=f'https://ccdn.lezhin.com/v2/comics/{k}/images/thumbnails/1.webp',
                          url=f"https://www.lezhin.com/{'ko' if cc == 'kr' else 'en'}/comic/{alias.get(k)}" if alias.get(k) else None))
    ser = [(t, sum(v[5] or 0 for v in D[t].values())) for t in ts]
    tdv = sum(x['dv'] for x in items if x['dv'] is not None) if p else None
    tds = sum(x['ds'] for x in items if x['ds'] is not None) if p else None
    dvd, dsd = {}, {}
    for a, b in zip(ts[:-1], ts[1:]):
        h2 = hrs(a, b)
        if h2 < 6: continue
        com = set(D[a]) & set(D[b])
        dvd[b[:10]] = sum(D[b][k][5] - D[a][k][5] for k in com) * 24 / h2
        dsd[b[:10]] = sum(D[b][k][6] - D[a][k][6] for k in com) * 24 / h2
    return dict(items=items, series=ser, dv=tdv, ds=tds, dv_daily=sorted(dvd.items()), ds_daily=sorted(dsd.items()))


def ranking(src, prefix):
    ts = tslist('select distinct ts from rankings where source=? order by ts', (src,))
    if not ts:
        return dict(items=[])
    D = {}
    for r in c.execute('select ts,item_id,title,genre,rank,img,change from rankings where source=?', (src,)):
        D.setdefault(r[0], {})[r[1]] = r
    lt = ts[-1]; p = prev_ts(ts, 6)
    items = []
    for k, r in D[lt].items():
        pr = D[p].get(k) if p else None
        items.append(dict(id=k, title=r[2], genre=r[3], rank=r[4], img=r[5], change=r[6], drank=(pr[4] - r[4]) if pr else None,
                          url=prefix + k if prefix else None))
    return dict(items=items, n=len(ts))


# ---------- 앱
pn = {'com.lezhin.comics': ('레진코믹스', 'KR'), 'com.bomcomics.bomtoon.playstore': ('봄툰', 'KR'), 'com.lezhin.snack': ('레진스낵', 'KR'),
      'com.balcony.boomtoon': ('LEZHIN TH', 'TH'), 'com.balcony.bomtoon.tw': ('BOMTOON TW', 'TW'), 'balcony.beltoon.jp': ('BeLTOON JP', 'JP'),
      'com.delitoon': ('DELITOON FR', 'FR'), 'de.delitoon': ('DELITOON DE', 'DE')}
pts = tslist('select distinct ts from play order by ts')
PD = {}
for r in c.execute('select ts,pkg,installs,rating_count,rating from play'):
    PD.setdefault(r[0], {})[r[1]] = r
pp = prev_ts(pts, 6)
apps = []
for k, r in PD[pts[-1]].items():
    pr = PD[pp].get(k) if pp else None
    apps.append(dict(name=pn.get(k, (k, ''))[0], country=pn.get(k, ('', '?'))[1], pkg=k, installs=r[2], rc=r[3], rating=r[4],
                     d=(r[2] - pr[2]) * 24 / hrs(pp, pts[-1]) if pr and r[2] and pr[2] else None))
app_series = {pn.get(k, (k,''))[0]: [(t, PD[t][k][2]) for t in pts if k in PD[t] and PD[t][k][2]] for k in pn}
ast = [dict(country=r[0], name=r[1], rc=r[2], rating=r[3]) for r in c.execute(
    'select country,name,rating_count,rating from appstore where ts=(select max(ts) from appstore)')]

# 레진 앱 양마켓 추이: 일자별 마지막 스냅샷 (플레이=정확 설치수·평점, 앱스토어=국가별 평점 수·평점)
def by_day(rows):
    d = {}
    for r in sorted(rows): d[r[0][:10]] = r
    return [d[k] for k in sorted(d)]
lz_mkt = []
for pkg, tid, label in [('com.lezhin.comics', 664973122, '레진코믹스'), ('com.lezhin.snack', 6751880104, '레진스낵')]:
    play = [dict(d=r[0][:10], ts=r[0], inst=r[1], rc=r[2], rating=r[3]) for r in by_day(
        c.execute('select ts,installs,rating_count,rating from play where pkg=?', (pkg,)).fetchall())]
    ios = {}
    for cc in ('kr', 'us', 'jp'):
        rows = by_day(c.execute('select ts,rating_count,rating from appstore where track_id=? and country=?', (tid, cc)).fetchall())
        if rows: ios[cc] = [dict(d=r[0][:10], rc=r[1], rating=r[2]) for r in rows]
    lz_mkt.append(dict(label=label, pkg=pkg, play=play, ios=ios))

payload = dict(
    generated=dt.datetime.now(KST).strftime('%Y-%m-%d %H:%M'), last=last, nsnap=len(tz), first=tz[0],
    teaz=dict(chars=chars, series=series, top=top, daily=daily, recon=recon, cum=cum, days=days, basis=basis,
              basis_label='직전 24h 환산' if daily else f'출시 후 {days}일 평균'),
    lezhin=dict(kr=lezhin('kr'), us=lezhin('us'), jp=ranking('lezhin_jp', 'https://lezhin.jp/comic/')),
    snack=ranking('snack', None), apps=apps, app_series=app_series, appstore=ast, lz_mkt=lz_mkt,
    peers=json.load(open(os.path.join(BASE, 'benchmark', 'peers.json'), encoding='utf-8')),
    fin=json.load(open(os.path.join(BASE, 'data', 'k_finance.json'))),
    price=json.load(open(os.path.join(BASE, 'data', 'k_price.json'))),
    runs=[dict(ts=r[0], src=r[1], ok=r[2], note=r[3]) for r in c.execute('select * from runs order by ts desc limit 30')],
)
