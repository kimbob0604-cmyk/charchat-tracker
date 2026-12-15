"""k.db·e.db + data + benchmark + 백테스트 → docs/index.html (캐릭터챗 트래커, GitHub Pages)."""
import os, json, datetime as dt
import build_k, build_e
BASE = os.path.dirname(os.path.abspath(__file__))
J = lambda *p: json.load(open(os.path.join(BASE, *p), encoding='utf-8'))
KST = dt.timezone(dt.timedelta(hours=9))
def close_only(px):  # 09:05 수집이면 오늘 행은 장중가 → 장 마감(15:40) 전이면 뺀다
    now = dt.datetime.now(KST)
    if px['d'] and px['d'][-1] == now.strftime('%Y%m%d') and now.strftime('%H%M') < '1540':
        px = {k: v[:-1] for k, v in px.items()}
    return px


def health():  # 화면 경고용: 실패한 단계, 마지막 수집의 실패 소스, 최근 30일 중 스냅샷이 없는 날
    today = dt.datetime.now(KST).date(); fails = []; missed = []
    for co, c in (('키다리', build_k.c), ('엔키AX', build_e.c)):
        fails += [f'{co} {s}' for s, in c.execute('select source from runs where ts=(select max(ts) from runs) and ok=0')]
        days = {r[0] for r in c.execute('select distinct substr(ts,1,10) from runs where ok=1')}
        if not days: continue
        d = max(dt.date.fromisoformat(min(days)), today - dt.timedelta(days=30))
        while d <= today:
            if str(d) not in days: missed.append((str(d), co))
            d += dt.timedelta(days=1)
    by_day = {}
    for d, co in missed: by_day.setdefault(d, []).append(co)
    return dict(steps=[x for x in os.environ.get('CHARCHAT_FAILED', '').split(',') if x], sources=fails,
                missed=[d if len(v) == 2 else f'{d} ({v[0]})' for d, v in sorted(by_day.items())])


build_k.payload['price'] = close_only(build_k.payload['price']); build_e.payload['price'] = close_only(build_e.payload['price'])
D = dict(generated=dt.datetime.now(KST).strftime('%Y-%m-%d %H:%M'), health=health(), k=build_k.payload, e=build_e.payload,
         topco=J('benchmark', 'toptoonchat.json'), bt=J('data', 'backtest.json'),
         idx={s: (lambda x: dict(d=x['d'][-300:], c=x['c'][-300:]))(J('data', f'idx_{s}.json')) for s in ('KOSDAQ', 'KOSPI')})
tpl = open(os.path.join(BASE, 'template.html'), encoding='utf-8').read()
out = tpl.replace('/*__DATA__*/null', json.dumps(D, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/'))
os.makedirs(os.path.join(BASE, 'docs'), exist_ok=True)
open(os.path.join(BASE, 'docs', 'index.html'), 'w', encoding='utf-8').write(out)
print('built', len(out) // 1024, 'KB · teaz', D['k']['nsnap'], 'snaps · topco', D['topco']['snapshot'])
