"""[엔키AX] e.db + data/e_*.json + benchmark → payload"""
import sqlite3, os, json, datetime as dt

BASE = os.path.dirname(os.path.abspath(__file__))
c = sqlite3.connect(os.path.join(BASE, 'e.db'))
KST = dt.timezone(dt.timedelta(hours=9))
J = lambda *p: json.load(open(os.path.join(BASE, *p), encoding='utf-8'))


def P(s):
    return dt.datetime.fromisoformat(s)


# 캐릭터별 7일 세션 (스냅샷 이력)
H = J('benchmark', 'topco_chars_hist.json'); ks = sorted(H); d7 = {}
if len(ks) > 1:
    last = ks[-1]; base = next((k for k in reversed(ks[:-1]) if (P(last) - P(k)).days >= 6), ks[0])
    days = max((P(last) - P(base)).total_seconds() / 86400, 1)
    d7 = {k: (v[0] - H[base][k][0]) * 7 / days for k, v in H[last].items() if k in H[base]}

# 앱스토어: 일자별 마지막 스냅샷
apps = {}
for ts, cc, tid, name, rc, rt, ver in c.execute('select * from appstore order by ts'):
    apps.setdefault(f'{tid}-{cc}', dict(tid=tid, cc=cc, name=name.strip(), pts={}))['pts'][ts[:10]] = [rc, rt, ver]
apps = [dict(a, pts=sorted([k] + v for k, v in a['pts'].items())) for a in apps.values()]

# 탑툰 랭킹 Top100 (주간·월간·연간): 조회수는 만 단위 반올림 공개값
def ranking(tab):
    ts = [r[0] for r in c.execute('select distinct ts from ranking where tab=? order by ts', (tab,))]
    if not ts: return dict(items=[], series=[], dv_daily=[])
    Dd = {}
    for r in c.execute('select ts,idx,title,rank,views,paid,complete,cid from ranking where tab=?', (tab,)):
        Dd.setdefault(r[0], {})[r[1]] = r
    hrs = lambda a, b: (P(b) - P(a)).total_seconds() / 3600
    lt = ts[-1]; p = next((t for t in reversed(ts[:-1]) if hrs(t, lt) >= 20), None)
    items = []
    for k, r in Dd[lt].items():
        pr = Dd[p].get(k) if p else None
        items.append(dict(id=k, title=r[2], rank=r[3], views=r[4], paid=r[5], done=r[6], url=f'https://toptoon.com/comic/ep_list/{r[7]}',
                          dv=(r[4] - pr[4]) * 24 / hrs(p, lt) if pr and r[4] is not None and pr[4] is not None else None,
                          drank=(pr[3] - r[3]) if pr else None, new=p is not None and pr is None))
    dvd = {}
    for a, b in zip(ts[:-1], ts[1:]):
        if hrs(a, b) < 20: continue
        com = set(Dd[a]) & set(Dd[b])
        dvd[b[:10]] = sum((Dd[b][k][4] or 0) - (Dd[a][k][4] or 0) for k in com) * 24 / hrs(a, b)
    return dict(items=items, series=[(t, sum(v[4] or 0 for v in Dd[t].values())) for t in ts], dv_daily=sorted(dvd.items()),
                last=lt, prev=p, nsnap=len(ts))


payload = dict(rank={t: ranking(t) for t in ('weekly', 'monthly', 'yearly')},
    generated=dt.datetime.now(KST).strftime('%Y-%m-%d %H:%M'),
    topco_d7=d7, thumbs=J('benchmark', 'topco_thumbs.json'),
    price=J('data', 'e_price.json'), fin=J('data', 'e_finance.json'), rep=J('data', 'e_reports.json'), apps=apps,
    runs=[dict(ts=r[0], src=r[1], ok=r[2], note=r[3]) for r in c.execute('select * from runs order by ts desc limit 40')])
