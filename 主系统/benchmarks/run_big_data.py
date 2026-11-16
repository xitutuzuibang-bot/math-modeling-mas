"""Generate a reproducible large fixture; measure actual ingestion and disk audit."""
import argparse
import csv
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import big_data

parser = argparse.ArgumentParser()
parser.add_argument('directory', type=Path)
parser.add_argument('--rows', type=int, default=1_000_000)
args = parser.parse_args()
args.directory.mkdir(parents=True, exist_ok=False)
source = args.directory / 'source.csv'
with source.open('w', newline='', encoding='utf-8') as stream:
    writer = csv.writer(stream)
    writer.writerow(['row_id', 'entity_id', 'partition', 'value'])
    for i in range(args.rows):
        writer.writerow([f'{i:010d}', f'E{i // 10}', ('train', 'validation', 'test')[(i // 10) % 3], i % 100])
start = time.perf_counter()
ingestion = big_data.ingest(source, args.directory / 'dataset',
    {'row_id': 'str', 'entity_id': 'str', 'partition': 'str', 'value': 'float'})
middle = time.perf_counter()
audit = big_data.audit(args.directory / 'dataset', key='row_id', group='entity_id', partition='partition')
result = {'rows': args.rows, 'source_bytes': source.stat().st_size, 'shards': len(ingestion['shards']),
          'ingest_seconds': middle - start, 'audit_seconds': time.perf_counter() - middle,
          'batch_rows': 50_000, 'max_observed_batch_bytes': ingestion['max_observed_batch_bytes'], 'audit': audit,
          'note': 'Synthetic benchmark on current machine; no claim of a hard RSS cap or semantic leakage clearance.'}
(args.directory / 'benchmark.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result, indent=2))
