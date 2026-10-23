import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import big_data as b


class BigDataTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.root = Path(self.temp.name)
        self.source = self.root / 'input.csv'
        self.source.write_text('id,x,group,partition\n001,1,A,train\n002,,B,test\n003,3,C,validation\n', encoding='utf-8')
        self.schema = {'id': 'str', 'x': 'float', 'group': 'str', 'partition': 'str'}
        self.out = self.root / 'dataset'

    def tearDown(self):
        self.temp.cleanup()

    def test_shards_types_nulls_and_global_audit(self):
        report = b.ingest(self.source, self.out, self.schema, batch_rows=2)
        self.assertEqual(report['rows'], 3)
        self.assertEqual(len(report['shards']), 2)
        import polars as pl
        frame = pl.read_parquet(self.out / report['shards'][0]['path'])
        self.assertEqual(frame['id'][0], '001')
        result = b.audit(self.out, key='id', group='group', partition='partition')
        self.assertTrue(result['passed'])
        self.assertEqual(result['nulls']['x'], 1)

    def test_resume_after_partial_run_and_reject_stale_source(self):
        first = b.ingest(self.source, self.out, self.schema, batch_rows=1, max_shards=1)
        self.assertFalse(first['complete'])
        final = b.ingest(self.source, self.out, self.schema, batch_rows=1, resume=True)
        self.assertTrue(final['complete'])
        self.assertEqual(final['rows'], 3)
        self.source.write_text(self.source.read_text() + '004,4,D,test\n')
        with self.assertRaisesRegex(ValueError, 'changed'):
            b.ingest(self.source, self.out, self.schema, batch_rows=1, resume=True)

    def test_duplicate_and_group_leakage_across_shards(self):
        self.source.write_text('id,x,group,partition\n001,1,A,train\n001,2,A,test\n', encoding='utf-8')
        b.ingest(self.source, self.out, self.schema, batch_rows=1)
        result = b.audit(self.out, key='id', group='group', partition='partition')
        self.assertFalse(result['passed'])
        self.assertEqual(result['duplicate_keys'], 1)
        self.assertEqual(result['group_overlap_rows'], 1)

    def test_invalid_values_and_budget_fail_without_complete_manifest(self):
        self.source.write_text('id,x,group,partition\n001,NaN,A,train\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            b.ingest(self.source, self.out, self.schema)
        self.assertFalse(json.loads((self.out / 'manifest.json').read_text(encoding='utf-8'))['complete'])

    def test_tampered_shard_blocks_resume_and_audit(self):
        result = b.ingest(self.source, self.out, self.schema)
        (self.out / result['shards'][0]['path']).write_bytes(b'broken')
        with self.assertRaisesRegex(ValueError, 'shard'):
            b.ingest(self.source, self.out, self.schema, resume=True)
        with self.assertRaisesRegex(ValueError, 'shard'):
            b.audit(self.out, key='id')

    def test_streaming_aggregation_matches_small_reference(self):
        b.ingest(self.source, self.out, self.schema, batch_rows=1)
        target = self.root / 'sum.parquet'
        b.aggregate(self.out, target, value='x', by='partition')
        import polars as pl
        values = dict(pl.read_parquet(target).select('partition', 'sum').iter_rows())
        self.assertEqual(values, {'train': 1., 'test': 0., 'validation': 3.})

    def test_disk_write_failure_preserves_recoverable_manifest(self):
        from unittest.mock import patch
        original = b.os.replace
        def fail_shard(source, target):
            if str(target).endswith('.parquet'):
                raise OSError('injected disk full')
            return original(source, target)
        with patch.object(b.os, 'replace', side_effect=fail_shard):
            with self.assertRaisesRegex(OSError, 'disk full'):
                b.ingest(self.source, self.out, self.schema, batch_rows=1)
        manifest = json.loads((self.out/'manifest.json').read_text(encoding='utf-8'))
        self.assertFalse(manifest['complete'])
        self.assertEqual(manifest['rows'], 0)
        recovered = b.ingest(self.source, self.out, self.schema, batch_rows=1, resume=True)
        self.assertEqual(recovered['rows'], 3)


if __name__ == '__main__':
    unittest.main()
