"""Build the offline reader from a pinned snapshot. Never executes project workloads."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import median
from urllib.parse import urlsplit
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'datasets/v0.2-beta'
SITE = ROOT / 'website/langmetry'
PIN = '1a6c98a105aa6d8efb33c52c40c8b30e9ec369701b44b06a070726a7eb68631d'
FILES = 'index.html app.js style.css logo.svg banner.svg coverage.svg data.js'.split()
FILES += 'instrument.js plots.js observatory.css space.woff2 plex.woff2 Space-OFL.txt Plex-OFL.txt'.split()
COLORS = {'Stable':'#168778', 'Experimental':'#ec7046', 'Insufficient Evidence':'#c29b39',
          'Unavailable':'#a4afbd', 'Unsupported':'#8573b9'}


def catalog(items, registry):
    """Validate a separately reviewed discovery-only feed, never measurement rows."""
    seen = set(registry)
    if not isinstance(items, list):
        raise ValueError('Expected a JSON array')
    for item in items:
        if not isinstance(item, dict) or set(item) != {'id','name','source'} or not all(
                isinstance(x, str) and x.strip() and not re.search(r'[<>\x00-\x1f]', x) for x in item.values()):
            raise ValueError('Unexpected catalog fields or content')
        link = urlsplit(item['source'])
        if (item['id'] in seen or not re.fullmatch('[a-z0-9][a-z0-9-]{0,79}', item['id'])
                or len(item['name']) > 120 or link.scheme != 'https' or not link.hostname
                or link.username is not None or link.query or '\\' in item['source']):
            raise ValueError('Conflicting catalog ID or invalid attribution')
        seen.add(item['id'])
    return items


def load(name):
    return map(json.loads, (BASE / f'jsonl/{name}.jsonl').read_text('utf8').splitlines())


def enrich(languages):
    registry = {r['id']: r for r in json.loads((BASE/'registry/languages.json').read_bytes())['languages']}
    candidates = json.loads((ROOT/'registry/candidates.json').read_bytes())
    leads = {(r['slug'], r['name'].casefold()): r for r in candidates}
    rules = json.loads((ROOT/'docs/observatory-identities.json').read_bytes())
    if len(leads) != len(candidates):
        raise ValueError('Ambiguous discovery identity')
    for slug, alias, name, source in rules['aliases']:
        reg = registry[slug]
        match = leads[alias, name.casefold()]
        if match['source'] != source or name.casefold() not in {s.casefold() for s in [reg['name'], *reg['aliases']]}:
            raise ValueError(f'Changed alias evidence for {slug}')
        leads[slug, reg['name'].casefold()] = match
    builds = {r['language']: r for r in load('implementations')}
    tools = {r['language']: r['runtime_tokens'].split(', ') for r in load('runtimes')}
    # The fourth column in the classification audit explicitly distinguishes
    # a dialect parent, family, and historical lineage. Do not infer links from shared tools.
    audit = {}
    for line in (ROOT/'docs/v3/CLASSIFICATION_V35.md').read_text('utf8').splitlines():
        match = re.match(r'^\[.*?\]\(../../implementations/([^/]+)/', line)
        if match and ' | ' in line:
            audit[match[1]] = line.split(' | ')[3]
    for x in languages:
        slug = x['id']
        reg = registry[slug]
        lead = leads.get((slug, x['name'].casefold()), {})
        if lead and (not lead['source'].startswith('https://') or any(
                [slug, lead['slug'], lead['name']] == blocked[:3] for blocked in rules['excluded'])):
            raise ValueError(f'Unresolved identity for {slug}')
        link = audit.get(slug, '—')
        family = link.removesuffix(' family') if link.endswith(' family') else lead.get('family')
        if not family and 'lisp' in reg['tags']:
            family = 'Lisp'
        x.update(year=lead.get('first_release_year'), citation=lead.get('source'),
                 family=family, lineage=None if link=='—' or link.endswith(' family') else link,
                 tags=reg['tags'], aliases=reg['aliases'], runtime=tools.get(slug, []),
                 paradigms=lead.get('paradigm') or [], auditedFamily=link.endswith(' family'))
        if slug in builds:
            b = builds[slug]
            source = b['source']
            folder = ROOT/'implementations'/slug
            if not (folder/source).is_file() or not (folder/source).resolve().is_relative_to(folder):
                raise ValueError(f'Invalid source for {slug}')
            x.update(sourceFile=source, hasReadme=(folder/'README.md').is_file(),
                     tool=b['compiler_name'], version=b['compiler_version_declared'], toolKind=b['compiler_kind'])


def sample_series(rows):
    samples = {}
    for x in load('raw_samples'):
        samples.setdefault(x['metric'], {}).setdefault(x['language'], []).append(x['value'])
    for k, group in rows.items():
        for slug, row in group.items():
            series = samples.get(k, {}).get(slug, [])
            series.sort()
            if len(series) != row['n'] or (series and (series[0], median(series), series[-1]) != (
                    row['minimum'], row['median'], row['maximum'])):
                raise ValueError(f'Sample mismatch for {slug} / {k}')
    return samples


def projection(extra):
    hashes = (BASE / 'checksums/sha256.json').read_bytes()
    if sha256(hashes).hexdigest() != PIN:
        raise ValueError('Unrecognized snapshot')
    for path, digest in json.loads(hashes).items():
        if sha256((BASE / path).read_bytes()).hexdigest() != digest:
            raise ValueError(f'Checksum mismatch in {path}')
    tests = {r['language']:r['tests_passed'] for r in load('correctness_results') if r['passed']}
    languages = [dict(id=x['id'], name=x['name'], kind=x['classification'], state=x['registry_status'],
                      native=x['native_sandbox_eligible'], tests=tests.get(x['id'])) for x in load('languages')]
    rows, metrics = {}, {}
    for x in load('validation'):
        key = x['metric']
        metrics[key] = [x['user_group'], x['unit']]
        rows.setdefault(key, {})[x['language']] = {k:x[k] for k in (
            'status','median','minimum','maximum','n','sessions','p95','reasons','warnings')}
    if len(metrics) != 13 or len(tests) != 102 or any(set(r) != set(tests) for r in rows.values()):
        raise ValueError('Incomplete measurement matrix')
    manifest = json.loads((BASE / 'metadata/manifest.json').read_bytes())
    enrich(languages)
    names = {s.casefold() for x in languages for s in (x['id'], x['name'], *x['aliases'])}
    for item in catalog(extra, set(names)):
        identity = {item['name'].strip().casefold(), item['id']}
        if names & identity:
            raise ValueError('Resolve catalog aliases before import')
        names.update(identity)
    return dict(languages=languages, rows=rows, metrics=metrics, tables=manifest['tables'], checksum=PIN,
                samples=sample_series(rows),
                catalog=extra)


def coverage(data):
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="670" viewBox="0 0 1080 670" font-family="Segoe UI, sans-serif" fill="#192837">',
           '<title>Evidence by metric across 102 implementations, v0.2-beta</title>',
           '<rect width="1080" height="670" fill="#f8f6ef"/>',
           '<text x="34" y="56" font-size="34" font-family="Georgia,serif">Evidence by metric</text>',
           '<text x="1046" y="52" text-anchor="end" font-size="16">LANGMETRY   /   102 IMPLEMENTATIONS</text>']
    for x, (key, color) in zip([34,168,375,651,853], COLORS.items()):
        out.append(f'<circle cx="{x+6}" cy="98" r="6" fill="{color}"/><text x="{x+20}" y="104" font-size="17">{key}</text>')
    order = ['warm_e2e_ms','throughput','persistent_ms','cold_e2e_ms']
    for i, key in enumerate(order + [m for m in data['metrics'] if m not in order]):
        counts = Counter(x['status'] for x in data['rows'][key].values())
        y, x = 134+i*37, 263
        out.append(f'<text x="34" y="{y+17}" font-size="17">{data["metrics"][key][0]}</text>')
        for status, color in COLORS.items():
            n = counts[status]
            if n:
                out.append(f'<rect x="{x}" y="{y}" width="{n*7.6:.2f}" height="23" fill="{color}"><title>{status} · {n}</title></rect>')
                if n >= 4:
                    out.append(f'<text x="{x+n*3.8}" y="{y+17}" text-anchor="middle" fill="{"white" if status=="Stable" else "#111d2b"}" font-size="15">{n}</text>')
                x += n*7.6
    out.append('<text x="34" y="642" font-size="16">v0.2-beta  /  Final validation · Each bar totals 102. Segments below four are unlabeled. Single Windows host.</text></svg>')
    return '\n'.join(out)


def banner(data):
    """A print projection of the reader's five registry tracks."""
    logo = (SITE / 'logo.svg').read_text('utf8').split('</title>')[1].split('</svg>')[0]
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 400" width="1280" height="400">',
           '<title>Langmetry — The science of programming languages.</title>',
           '<desc>One mark per registry record, grouped by implementation toolchain kind or unimplemented state.</desc>',
           '<rect width="1280" height="400" fill="#0c0e0d"/>',
           f'<g transform="translate(68 62)">{logo}</g>',
           '<g fill="#f0f0e9" font-family="Arial,sans-serif">',
           '<text x="64" y="246" font-size="120" font-weight="600" letter-spacing="-8">Langmetry</text>',
           '<text x="72" y="315" font-size="34" fill="#d5fc73">The science of programming languages.</text></g>']
    counts = Counter(x.get('toolKind',x['state']) for x in data['languages'])
    for key, shade, r, angle, tilt in [('compiler','#d5fc73',224,-29,.59), ('interpreter','#9bdfd3',195,47,.52),
            ('runtime','#f8ffd9',110,-55,.74), ('awaiting_runtime','#f1b176',166,-89,.47), ('planned','#ff7452',137,12,.55)]:
        out.append(f'<g transform="translate(975 200) rotate({angle})" fill="{shade}"><title>{key} · {counts[key]}</title>')
        out.append(f'<ellipse rx="{r}" ry="{r*tilt}" fill="none" stroke="{shade}" opacity=".5"/>')
        for i in range(counts[key]):
            a = math.tau*i/counts[key]
            out.append(f'<circle cx="{r*math.cos(a):.2f}" cy="{tilt*r*math.sin(a):.2f}" r="{4+1.7*math.sin(a):.2f}" opacity="{.7+.3*math.sin(a):.2f}"/>')
        out.append('</g>')
    out.append('</svg>')
    return '\n'.join(out)


def private_content(content):
    return re.search(rb'(?i)(\b[a-z]:[\\/]|/home/|MAGPIE_LOCAL_KEY|work/v3|BEGIN .*PRIVATE KEY)', content)


def package():
    path = ROOT / 'work/v351/langmetry-beta.zip'
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path.with_suffix('.tmp'), 'w') as archive:
        for name in FILES:
            file = SITE / name
            content = file.read_bytes()
            if file.is_symlink() or (file.suffix != '.woff2' and private_content(content)):
                raise ValueError(f'Check private content in {name}')
            archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
    path.with_suffix('.tmp').replace(path)
    print(path.name, path.stat().st_size, sha256(path.read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', type=Path, help='Separately audited discovery JSON')
    parser.add_argument('--package', action='store_true')
    args = parser.parse_args()
    data = projection(json.loads(args.catalog.read_bytes()) if args.catalog else [])
    SITE.mkdir(exist_ok=True)
    (SITE / 'data.js').write_bytes(('window.LANGMETRY=' + json.dumps(data, separators=(',',':'), allow_nan=False)).encode())
    (SITE / 'coverage.svg').write_bytes(coverage(data).encode())
    (SITE / 'banner.svg').write_bytes(banner(data).encode())
    if args.package:
        package()
