"""인터넷 아카이브(Wayback)에 남은 레진 KR 랭킹 페이지에서 실시간 Top100 누적 조회·구독을 꺼내 과거 이력을 만든다.
한 번 받은 스냅샷은 raw/wayback/ 에 두고 다시 받지 않음. 출력 data/lezhin_hist.json. 요청 간 3초."""
import json, os, re, time, urllib.request
BASE = os.path.dirname(os.path.abspath(__file__)); RAW = os.path.join(BASE, 'raw', 'wayback'); os.makedirs(RAW, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 (research; one request per snapshot)'}


def get(url):
    b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read(); time.sleep(3); return b.decode('utf-8', 'ignore')


def parse(raw):
    s = raw.replace('\\"', '"'); out = {}
    for m in re.finditer(r'\{"id":(\d+),"alias":"([^"]+)","title":"((?:[^"\\]|\\.)*)"', s):
        c = s[m.end():m.end() + 6000]; mm = re.search(r'\{"id":\d', c); c = c if not mm else c[:mm.start()]
        rk = re.search(r'"currentRank":(\d+),"viewCount":(\d+)', c); sb = re.search(r'"subscriptions":(\d+)', c)
        if rk and m.group(1) not in out:
            out[m.group(1)] = dict(t=m.group(3), r=int(rk.group(1)), v=int(rk.group(2)), s=int(sb.group(1)) if sb else None)
    return out


def main():
    cdx = json.loads(get('https://web.archive.org/cdx/search/cdx?url=www.lezhin.com/ko/ranking&from=2023&output=json&fl=timestamp,original&filter=statuscode:200&collapse=timestamp:8'))[1:]
    snaps = {}
    for ts, orig in cdx:
        f = os.path.join(RAW, f'lezhin_ko_base_{ts}.html')
        if not os.path.exists(f):
            try: open(f, 'w', encoding='utf-8').write(get(f'https://web.archive.org/web/{ts}id_/{orig}'))
            except Exception as e: print('fail', ts, e); continue
        o = parse(open(f, encoding='utf-8').read())
        if len(o) >= 50: snaps[ts[:8]] = o
        print(ts[:8], orig[-40:], len(o))
    json.dump(snaps, open(os.path.join(BASE, 'data', 'lezhin_hist.json'), 'w'), ensure_ascii=False)
    print('snapshots with data', len(snaps))


if __name__ == '__main__':
    main()
