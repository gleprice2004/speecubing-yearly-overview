import csv, io, sys, re, json, zipfile
from collections import defaultdict as dd, Counter
from statistics import median

z = zipfile.ZipFile(sys.argv[1]); Y = int(sys.argv[2]); csv.field_size_limit(10**9)
def table(t):
    name = next(n for n in z.namelist() if n.lower().endswith(t + '.tsv'))
    with z.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, 'utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE)

countries = {r['id']: r for r in table('countries')}
iso = lambda cid: countries.get(cid, {}).get('iso2', cid)
person = {r['wca_id']: iso(r['country_id']) for r in table('persons') if r['sub_id'] == '1'}
comps = {r['id']: r for r in table('competitions') if r['cancelled'] != '1'}
date = {k: (int(c['year']), int(c['month']), int(c['day'])) for k, c in comps.items()}
ROUND = {'h':0,'0':0,'d':1,'1':1,'b':5,'2':2,'e':2,'g':2,'3':3,'c':6,'f':6}

first, old, rows, prev = {}, {}, [], dd(set)
for r in table('results'):
    c, p, e = r['competition_id'], r['person_id'], r['event_id']
    if c not in date: continue
    y = date[c][0]
    if p not in first or date[c] < first[p]: first[p] = date[c]
    if y == Y - 1: prev[e].add(p)
    if y < Y:
        for k in ('best', 'average'):
            v = int(r[k])
            if v > 0: old[p, e, k] = min(v, old.get((p, e, k), v))
    elif y == Y:
        rows.append((date[c], ROUND.get(r['round_type_id'], 3), int(r['id']), c, p, e,
                     int(r['best']), int(r['average']), r['regional_single_record'], r['regional_average_record']))
rows.sort()

best, at, people, evp, evres, evpbs = dict(old), dd(set), set(), dd(set), Counter(), dd(Counter)
evcomps, nat, natev, natprev = dd(set), dd(set), dd(lambda: dd(set)), dd(lambda: dd(set))
recs, rc, re_, rcomp, winners = Counter(), Counter(), Counter(), Counter(), set()
for d, _, rid, c, p, e, b, a, rs, ra in rows:
    home = person.get(p, '?')
    at[c].add(p); people.add(p); evp[e].add(p); evres[e] += 1; evcomps[e].add(c)
    nat[home].add(p); natev[home][e].add(p)
    for k, v, rec in (('best', b, rs), ('average', a, ra)):
        if v > 0 and v <= best.get((p, e, k), v):
            best[p, e, k] = v; evpbs[e][p] += 1
        if rec and rec != 'NULL':
            kind = 'world' if rec == 'WR' else 'national' if rec == 'NR' else 'continental'
            recs[kind] += 1; rc[home] += 1; re_[e] += 1; rcomp[c] += 1
            if rec == 'WR': winners.add(home)
for p, e in {(p, e) for p in people for e in evp if p in evp[e]}:
    pass
for p, c in ((p, c) for c in comps if date[c][0] == Y - 1 for p in []):
    pass

ids = {r[2] for r in rows}
solves = sum(1 for r in table('result_attempts') if int(r['result_id']) in ids and int(r['value']) > 0)

gain, natgain = dd(list), dd(lambda: dd(list))
for (p, e, k), v in old.items():
    if k == 'average' and p in evp.get(e, ()) and e != '333mbf':
        g = (v - best[p, e, k]) / v * 100
        gain[e].append(g); natgain[person.get(p, '?')][e].append(g)

held = {c: comps[c] for c in at}
hosted = Counter(iso(c['country_id']) for c in held.values())
strip = lambda n: re.sub(r'\b(19|20)\d\d\b', '', n).strip()
seen = {strip(c['name']) for k, c in comps.items() if date[k][0] < Y}
ranked = Counter(r['event_id'] for r in table('ranks_single'))
sizes = dd(list)
for c in held: sizes[iso(held[c]['country_id'])].append(len(at[c]))

prevnat = dd(Counter)
for r in table('results'):
    c = r['competition_id']
    if c in date and date[c][0] == Y - 1:
        natprev[person.get(r['person_id'], '?')][r['event_id']].add(r['person_id'])

events = {}
for e, s in evp.items():
    top = Counter(person.get(p, '?') for p in s).most_common(3)
    events[e] = dict(people=len(s), comps=len(evcomps[e]), results=evres[e], pbs=sum(evpbs[e].values()),
        pbPeople=len(evpbs[e]), share=round(len(s) / len(people) * 100, 1),
        growth=round((len(s) / len(prev[e]) - 1) * 100, 1) if prev[e] else None,
        top=top, ranked=ranked[e], gain=median(gain[e]) if gain[e] else None)

nations = {}
for n in set(nat) | set(hosted):
    ev = natev[n]
    growth = {e: (len(s) / len(natprev[n][e]) - 1) * 100 for e, s in ev.items() if len(natprev[n][e]) >= 10}
    nations[n] = dict(people=len(nat[n]), comps=hosted[n],
        popular=max(ev, key=lambda e: len(ev[e])) if ev else None,
        fastest=max(growth, key=growth.get) if growth else None,
        size=round(sum(sizes[n]) / len(sizes[n])) if sizes[n] else 0,
        gain={e: median(v) for e, v in natgain[n].items()})

cont = Counter(countries[c['country_id']]['continent_id'].lstrip('_') for c in held.values() if c['country_id'] in countries)
topc = rcomp.most_common(1)
out = dict(year=Y, comps=len(held), people=len(people), participations=sum(map(len, at.values())),
    results=len(rows), solves=solves, countries=len(hosted), cities=len({(c['city_name'], c['country_id']) for c in held.values()}),
    newPeople=sum(1 for p in people if first[p][0] == Y),
    newComps=sum(1 for c in held.values() if strip(c['name']) not in seen),
    continents=cont, pbPeople=len({p for x in evpbs.values() for p in x}), records=recs, wrCountries=len(winners),
    recEvent=re_.most_common(1), recCountry=rc.most_common(1),
    recComp=[[comps[c]['name'], n] for c, n in topc], events=events, nations=nations)
with open(f'world-{Y}.js', 'w', encoding='utf-8') as f:
    f.write('window.WORLD=' + json.dumps(out) + ';')
print('Done')