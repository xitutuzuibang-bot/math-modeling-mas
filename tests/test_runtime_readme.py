import unittest
import test_writing_pipeline as writing


class RuntimeReadmeTests(unittest.TestCase):
    def test_generated_runtime_readme_is_not_part_of_distribution(self):
        fixture = writing.WritingPipelineTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        cache = fixture.root / 'runs' / 'matlab' / 'temp'
        cache.mkdir(parents=True)
        (cache / 'README').write_text('Generated graphics cache')
        self.assertEqual(fixture.mm.validate(fixture.root), [])
        extra = fixture.root / 'docs'
        extra.mkdir(exist_ok=True)
        (extra / 'README.md').write_text('Unwanted distribution README')
        self.assertTrue(any('extra README' in x for x in fixture.mm.validate(fixture.root)))
