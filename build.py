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


build_k.payload['price'] = close_only(build_k.payload['price']); build_e.payload['price'] = close_only(build_e.payload['price'])
D = dict(generated=dt.datetime.now(KST).strftime('%Y-%m-%d %H:%M'), k=build_k.payload, e=build_e.payload,
         topco=J('benchmark', 'toptoonchat.json'), bt=J('data', 'backtest.json'),
         idx={s: (lambda x: dict(d=x['d'][-300:], c=x['c'][-300:]))(J('data', f'idx_{s}.json')) for s in ('KOSDAQ', 'KOSPI')})
tpl = open(os.path.join(BASE, 'template.html'), encoding='utf-8').read()
out = tpl.replace('/*__DATA__*/null', json.dumps(D, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/'))
os.makedirs(os.path.join(BASE, 'docs'), exist_ok=True)
open(os.path.join(BASE, 'docs', 'index.html'), 'w', encoding='utf-8').write(out)
print('built', len(out) // 1024, 'KB · teaz', D['k']['nsnap'], 'snaps · topco', D['topco']['snapshot'])
