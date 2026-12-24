"""Look up recordings before selecting new gameplay, without decoding video."""
import argparse
import csv
import hashlib
from pathlib import Path


def lookup(row, start, end):
    if not 0 <= start <= end < int(row['frames']):
        raise ValueError('Outside recording')
    spans = []
    if row.get('ui_flicker_start_end'):
        first, last = map(int, row['ui_flicker_start_end'].split(':'))
        spans.append((first, last))
        spans.extend((i, i+n) for n in range(2, 7) for i in range(first, last-n+1, n))
    if row.get('scan4_start_last_stride'):
        first, last, step = map(int, row['scan4_start_last_stride'].split(':'))
        spans.extend((i, i+4) for i in range(first, last+1, step))
    spans.extend((int(s), int(s)+4) for s in row.get('selected4_starts', '').split())
    spans.extend((int(s), int(s)+4) for s in row.get('natural_ui4_starts', '').split())
    spans.extend((int(s), int(s)+n) for s in row.get('ui_event2_4_starts', '').split()
                 for n in (2, 4))
    for entry in row['other_start+n'].split():
        i, n = map(int, entry.split('+'))
        spans.append((i, i+n))
    if (start, end) in spans:
        return 'EXACT'
    if any(i <= end and start <= j for i, j in spans):
        return 'OVERLAP'
    points = set(map(int, row.get('legacy_mid', '').split()))
    if row.get('cut_guard', '').endswith(' still'):
        points.add(int(row['cut_guard'].split()[0]))
    if any(start <= i <= end for i in points):
        return 'USED_FRAME'
    return 'KNOWN_CLIP_UNCONFIRMED_RANGE'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('file', type=Path)
    p.add_argument('--span', nargs=2, type=int, metavar=('START', 'END'))
    args = p.parse_args()
    with Path(__file__).with_name('tested.csv').open(encoding='utf8') as f:
        index = {r['sha256']: r for r in csv.DictReader(f)}
    with (Path(__file__).parents[1] / 'hdr_display/clips.csv').open(encoding='utf8') as f:
        index.update({r['sha256']: r for r in csv.DictReader(f)})
    paths = sorted(p for p in args.file.rglob('*') if p.is_file() and p.suffix.lower() in ('.h264', '.mp4')) \
        if args.file.is_dir() else [args.file]
    if not paths:
        p.error('No MP4 or H.264 files')
    for path in paths:
        h = hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024*1024), b''):
                h.update(chunk)
        row = index.get(h.hexdigest())
        if row:
            status = lookup(row, *args.span) if args.span else 'KNOWN'
            print(status, row['id'], row['game'], path)
        else:
            print('UNLISTED_HASH', h.hexdigest(), path)


if __name__ == '__main__':
    main()
