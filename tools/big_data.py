"""Bounded-batch CSV ingestion, resumable Parquet shards and disk-backed audits."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import sqlite3
import tempfile
import time

from quality_gates import sha256, within


def atomic_json(path, value):
    partial = path.with_suffix('.json.partial')
    partial.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    os.replace(partial, path)


def validate_dataset(directory, *, complete=True):
    directory = Path(directory).resolve()
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    if complete and not manifest['complete']:
        raise ValueError('dataset incomplete')
    import polars as pl
    rows = 0
    for shard in manifest['shards']:
        path = within(directory, shard['path'])
        if not path.is_file() or sha256(path) != shard['sha256']:
            raise ValueError('missing or changed shard')
        frame = pl.read_parquet(path)
        if frame.height != shard['rows'] or frame.columns != list(manifest['schema']):
            raise ValueError('shard row/schema mismatch')
        rows += frame.height
    if rows != manifest['rows']:
        raise ValueError('dataset row count mismatch')
    return manifest


def ingest(source, directory, schema, *, batch_rows=50_000, max_batch_bytes=32*1024*1024,
           resume=False, max_shards=None):
    """Memory is bounded by batch limits, not total rows; limits are not a hard RSS cap.

    Resume re-scans/skips committed CSV records (including quoted multiline fields).
    A shard is committed only when its atomic manifest update completes.
    """
    import polars as pl
    types = {'str': pl.String, 'int': pl.Int64, 'float': pl.Float64}
    if (not isinstance(schema, dict) or not schema or any(v not in types for v in schema.values())
            or type(batch_rows) is not int or batch_rows < 1 or type(max_batch_bytes) is not int or max_batch_bytes < 1):
        raise ValueError('explicit str/int/float schema and positive batch budgets required')
    source, directory = Path(source).resolve(), Path(directory).resolve()
    if source.is_relative_to(directory):
        raise ValueError('source must be outside derived dataset directory')
    config = {'schema': schema, 'batch_rows': batch_rows, 'max_batch_bytes': max_batch_bytes,
              'source_sha256': sha256(source), 'code_sha256': sha256(__file__)}
    path = directory / 'manifest.json'
    if resume:
        report = validate_dataset(directory, complete=False)
        if report['config'] != config:
            raise ValueError('source/config/code changed; start a new dataset')
        if report['complete']:
            return report
    else:
        directory.mkdir(parents=True, exist_ok=False)
        report = {'complete': False, 'rows': 0, 'schema': schema, 'config': config, 'shards': [],
                  'source': str(source), 'max_observed_batch_bytes': 0}
        atomic_json(path, report)
    batch, batch_bytes, written = [], 0, 0
    def flush():
        nonlocal batch, batch_bytes, written
        if not batch:
            return
        name = f'part-{len(report["shards"]):06d}.parquet'
        target = directory / name
        partial = target.with_suffix('.parquet.partial')
        pl.DataFrame(batch, schema={key: types[value] for key, value in schema.items()}, orient='row').write_parquet(partial, compression='zstd')
        os.replace(partial, target)
        report['shards'].append({'path': name, 'rows': len(batch), 'sha256': sha256(target)})
        report['rows'] += len(batch)
        report['max_observed_batch_bytes'] = max(report['max_observed_batch_bytes'], batch_bytes)
        atomic_json(path, report)
        batch, batch_bytes = [], 0
        written += 1
    with source.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, None)
        if header != list(schema):
            raise ValueError('CSV header must match explicit ordered schema exactly')
        skip = report['rows']
        for number, row in enumerate(reader, 1):
            if number <= skip:
                continue
            if len(row) != len(header):
                raise ValueError(f'ragged CSV at record {number}')
            size = sum(len(value.encode('utf-8')) + 64 for value in row)
            if size > max_batch_bytes:
                raise ValueError(f'record {number} exceeds batch byte budget')
            if batch and (len(batch) >= batch_rows or batch_bytes + size > max_batch_bytes):
                flush()
                if max_shards is not None and written >= max_shards:
                    return report
            converted = []
            for key, value in zip(header, row):
                if value == '':
                    converted.append(None)
                elif schema[key] == 'str':
                    converted.append(value)
                else:
                    numeric = int(value) if schema[key] == 'int' else float(value)
                    if not math.isfinite(numeric):
                        raise ValueError(f'nonfinite {key} at record {number}')
                    converted.append(numeric)
            batch.append(converted)
            batch_bytes += size
        flush()
    if sha256(source) != config['source_sha256']:
        raise ValueError('source changed during ingestion')
    report['complete'] = True
    atomic_json(path, report)
    return report


def audit(directory, *, key, group=None, partition=None):
    """Exact global key/group checks spill to SQLite; no global Python ID set."""
    import polars as pl
    directory = Path(directory).resolve()
    report = validate_dataset(directory)
    required = [key] + ([group, partition] if group else [])
    if any(value not in report['schema'] for value in required):
        raise ValueError('audit columns missing (group requires partition)')
    nulls = dict.fromkeys(report['schema'], 0)
    duplicates = overlap = missing_keys = 0
    with tempfile.TemporaryDirectory(dir=directory) as scratch:
        db = sqlite3.connect(str(Path(scratch) / 'index.sqlite'))
        try:
            db.execute('PRAGMA cache_size=-8192')
            db.execute('PRAGMA temp_store=FILE')
            db.execute('CREATE TABLE ids(value TEXT PRIMARY KEY) WITHOUT ROWID')
            db.execute('CREATE TABLE groups(value TEXT PRIMARY KEY, partition TEXT) WITHOUT ROWID')
            for shard in report['shards']:
                frame = pl.read_parquet(directory / shard['path'])
                for column in frame.columns:
                    nulls[column] += frame[column].null_count()
                for row in frame.select(required).iter_rows():
                    if row[0] is None:
                        missing_keys += 1
                    else:
                        try:
                            db.execute('INSERT INTO ids VALUES (?)', (str(row[0]),))
                        except sqlite3.IntegrityError:
                            duplicates += 1
                    if group:
                        if row[1] is None or row[2] is None:
                            missing_keys += 1
                            continue
                        value, part = str(row[1]), str(row[2])
                        existing = db.execute('SELECT partition FROM groups WHERE value=?', (value,)).fetchone()
                        if existing and existing[0] != part:
                            overlap += 1
                        elif not existing:
                            db.execute('INSERT INTO groups VALUES (?,?)', (value, part))
                db.commit()
        finally:
            db.close()
    return {'passed': duplicates == overlap == missing_keys == 0, 'rows': report['rows'], 'nulls': nulls,
            'duplicate_keys': duplicates, 'group_overlap_rows': overlap, 'missing_keys': missing_keys,
            'manifest_sha256': sha256(directory / 'manifest.json'),
            'scope': 'exact ID and strict entity isolation; not full ML semantic leakage clearance'}


def aggregate(directory, output, *, value, by):
    """Projection and grouping use Polars streaming execution and write directly to disk.

    High-cardinality grouping can still require significant operator state.
    """
    import polars as pl
    directory, output = Path(directory).resolve(), Path(output).resolve()
    report = validate_dataset(directory)
    if output.is_relative_to(directory) or output.exists():
        raise ValueError('aggregate output must be new and outside immutable dataset')
    if value not in report['schema'] or by not in report['schema'] or report['schema'][value] not in ('int', 'float'):
        raise ValueError('numeric value and existing grouping column required')
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_suffix('.parquet.partial')
    paths = [str(directory / shard['path']) for shard in report['shards']]
    if not paths:
        raise ValueError('cannot aggregate empty dataset')
    try:
        (pl.scan_parquet(paths).select(by, value).group_by(by)
         .agg(pl.col(value).sum().alias('sum'), pl.col(value).count().alias('nonnull_count'),
              pl.len().alias('rows')).sink_parquet(partial, engine='streaming'))
        os.replace(partial, output)
    finally:
        partial.unlink(missing_ok=True)
    return {'path': str(output), 'sha256': sha256(output), 'dataset_manifest_sha256': sha256(directory / 'manifest.json')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    load = sub.add_parser('ingest')
    load.add_argument('source', type=Path)
    load.add_argument('directory', type=Path)
    load.add_argument('--schema', type=Path, required=True)
    load.add_argument('--batch-rows', type=int, default=50_000)
    load.add_argument('--max-batch-bytes', type=int, default=32*1024*1024)
    load.add_argument('--resume', action='store_true')
    check = sub.add_parser('audit')
    check.add_argument('directory', type=Path)
    check.add_argument('--key', required=True)
    check.add_argument('--group')
    check.add_argument('--partition')
    summ = sub.add_parser('aggregate')
    summ.add_argument('directory', type=Path)
    summ.add_argument('output', type=Path)
    summ.add_argument('--value', required=True)
    summ.add_argument('--by', required=True)
    args = parser.parse_args()
    try:
        if args.command == 'ingest':
            result = ingest(args.source, args.directory, json.loads(args.schema.read_text(encoding='utf-8-sig')),
                            batch_rows=args.batch_rows, max_batch_bytes=args.max_batch_bytes, resume=args.resume)
        elif args.command == 'audit':
            result = audit(args.directory, key=args.key, group=args.group, partition=args.partition)
        else:
            result = aggregate(args.directory, args.output, value=args.value, by=args.by)
    except (ValueError, OSError, csv.Error) as exc:
        result = {'passed': False, 'errors': [str(exc)]}
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    raise SystemExit(result.get('passed') is False)


if __name__ == '__main__':
    main()
