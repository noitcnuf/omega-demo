"""python build_page.py: writes docs/index.html, the whole demo in one file: the answers, the records behind each figure and the
refusals of the spoiled drafts, all taken from a run of the check and not typed in."""
import json
import re
import sys
from pathlib import Path

from omega_demo.check import check
from omega_demo.company import DATA_DATE, build, fingerprint
from omega_demo.queries import DAY, QUERIES, behind, run
from omega_demo.recount import recount
from omega_demo.store import answers, drafts

ROOT = Path(__file__).resolve().parent
VIDEO = 'omega-video.mp4'


def tidy(sql):
    """A query as a reader sees it: the dates filled in, the indentation of the source file gone."""
    for name, day in DAY.items():
        sql = re.sub(rf':{name}\b', f"'{day}'", sql)
    return re.sub(r'\n\s+', '\n  ', sql.strip())


def page():
    db = build()
    used, shown = set(), {}
    for key, answer in answers().items():
        refusals = check(db, answer)
        if refusals:
            sys.exit(f'{key} does not pass its own check: {refusals}')
        shown[key] = {k: answer[k] for k in ('tr', 'en', 'bindings')}
        for b in answer['bindings'].values():
            used |= {x['query'] for x in (b, b.get('of', {})) if 'query' in x}
    sources = {}
    for name in sorted(used):
        rows, again = run(db, name), recount(db, name)
        sources[name] = {'rows': rows, 'again': again, 'sum': QUERIES[name].adds_up, 'sql': tidy(QUERIES[name].rows),
                         'behind': {str(r['id']): behind(db, name, r['id']) for r in rows}}
    spoiled = [{'id': d['id'], 'rule': d['breaks'], 'tr': d['tr'], 'en': d['en'],
                'refusals': [r._asdict() for r in check(db, a)]} for d, a in drafts()]
    counts = {t: db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ('invoice', 'line', 'payment', 'purchase')}
    data = {'date': DATA_DATE.isoformat(), 'windows': DAY, 'data': fingerprint(db)[:16], 'counts': counts, 'answers': shown, 'sources': sources,
            'drafts': spoiled, 'video': VIDEO if (ROOT / 'docs' / VIDEO).exists() else None}
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':'), sort_keys=True).replace('<', '\\u003c')
    return (ROOT / 'web' / 'template.html').read_text(encoding='utf-8').replace('"__DATA__"', text)


if __name__ == '__main__':
    target = ROOT / 'docs' / 'index.html'
    new = page()
    if '--check' in sys.argv[1:]:
        sys.exit(0 if target.read_text(encoding='utf-8') == new else 'docs/index.html is not what this code builds; run build_page.py')
    target.parent.mkdir(exist_ok=True)
    target.write_text(new, encoding='utf-8')
    print(target.relative_to(ROOT), len(new.encode()), 'bytes')
