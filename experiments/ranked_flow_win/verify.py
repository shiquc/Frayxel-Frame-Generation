"""Check the compressed records, source ranges and per-preset quality/cost tables offline."""
import csv
import hashlib
import io
import math
import statistics
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent


def check_archive(path):
    expected, name = path.with_suffix('.zip.sha256').read_text().split()
    assert name == path.name and hashlib.sha256(path.read_bytes()).hexdigest() == expected
    with ZipFile(path) as z:
        manifest = z.read('CONTENTS.sha256').decode().splitlines()
        assert len(manifest) + 1 == len(set(z.namelist())) == len(z.namelist())
        for line in manifest:
            digest, item = line.split('  ', 1)
            assert hashlib.sha256(z.read(item)).hexdigest() == digest, item
    print(path.name, len(manifest), 'files verified')


def load(fp):
    return list(csv.DictReader(fp))


def check_ranges():
    with (HERE.parent / 'game_library' / 'tested.csv').open(encoding='utf-8-sig') as fp:
        clips = {r['id']: r for r in load(fp)}
    with (HERE / 'clips.csv').open(encoding='utf-8-sig') as fp:
        rows = load(fp)
    assert len({(r['id'], r['start']) for r in rows}) == len(rows) == 91
    assert sum(r['category'] == 'extra' for r in rows) == 21
    for row in rows:
        clip = clips[row['id']]
        assert row['start'] + '+' + row['span'] in clip['other_start+n'].split()
        assert 0 <= int(row['start']) < int(clip['frames']) - int(row['span'])


def check_sdk():
    path = HERE / 'validation.zip'
    expected, name = path.with_suffix('.zip.sha256').read_text().split()
    assert name == path.name and hashlib.sha256(path.read_bytes()).hexdigest() == expected
    with ZipFile(path) as z:
        assert z.testzip() is None
        for tier in (0, 1, 2):
            def hashes(mode):
                raw = z.read(f'flow5adaptive/validation/hashes-{mode}-{tier}.csv')
                return load(io.StringIO(raw.decode()))

            lab = hashes('lab')
            assert len(lab) == 1050
            for mode, field, count in [('integration', 'rgba', 1050), ('off', 'original', 150)]:
                sdk = hashes(mode)
                keys = ('tier', 'scene', 'start', 'n', 'phase')
                assert len({tuple(row[k] for k in keys) for row in sdk}) == len(sdk) == count
                for actual, reference in zip(sdk, lab):
                    assert all(actual[k] == reference[k] for k in keys)
                    assert len(actual['rgba']) == 64 and actual['rgba'] == reference[field]
    print('SDK outputs matched 3150 candidate and 450 baseline RGBA frames')


def verify():
    check_ranges()
    check_sdk()
    for name in ['research', 'records']:
        check_archive(HERE / (name + '.zip'))
    with ZipFile(HERE / 'records.zip') as z:
        def data(name):
            return load(io.StringIO(z.read('flow5adaptive/' + name + '.csv').decode('utf-8-sig')))

        for tier in (0, 2, 1):
            if tier == 1:
                code = '103040303'
                rows = data('performance/quality')
                times = data('performance/repeat')
                summary = data('performance/summary')
                speed = [r for r in data('performance/speed') if r['test'] == 'repeat']
            else:
                code = '103020349'
                rows = data('multipliers/low' + str(tier)) + data('high/stable' + str(tier))
                times = data('multipliers/paired' + str(tier)) + data('high/paired' + str(tier))
                summary = [r for r in data('multipliers/results') if int(r['tier']) == tier]
                speed = summary

            for n in range(2, 7):
                def select(source):
                    return [r for r in source if int(r['n']) == n and r['code'] == code
                            and r.get('scope', 'all') == 'all' and r.get('suite', 'real') == 'real']

                batch = select(rows)
                assert len(batch) == 70 * (24 // n) * (n - 1)
                assert len({(r['scene'], r['first'], r['phase']) for r in batch}) == len(batch)
                assert all(int(r['first']) + int(r['phase']) == int(r['ref']) for r in batch)
                result, = select(summary)
                losses = sum(int(r['trial']) > int(r['base']) for r in batch)
                assert losses == int(result['losses'])
                for key, base, trial in [('rgb', 'base', 'trial'), ('grad', 'bgrad', 'tgrad')]:
                    ratio = sum(int(r[trial]) for r in batch) / sum(int(r[base]) for r in batch)
                    assert math.isclose((ratio - 1) * 100, float(result[key]), abs_tol=1e-8)
                timed = select(times)
                assert len(timed) == 288 and len({r['scene'] for r in timed}) == 72
                delta = statistics.median(float(r['total']) - float(r['base']) for r in timed)
                timing, = select(speed)
                assert math.isclose(delta, float(timing['extra']), abs_tol=1e-8)
                print(tier, n, 'frames', len(batch), 'losses', losses, 'ms', round(delta, 4))


if __name__ == '__main__':
    verify()
