import json
import ntpath
import posixpath
import tempfile
import unittest
from pathlib import Path
from benchmarks import read_index_workload as workload


class NativeSourcePaths(unittest.TestCase):
    def test_generated_source_paths_are_absolute_on_current_platform(self):
        with tempfile.TemporaryDirectory(prefix='selfos-native-source-') as temporary:
            vault = workload.make_workload(Path(temporary) / 'vault', 4)
            state = json.loads((vault / '.knowledge_pipeline.json').read_text(encoding='utf-8'))
            for source in state['sources'].values():
                self.assertTrue(Path(source['path']).is_absolute(), source['path'])

    def test_windows_keeps_original_fixture_path(self):
        value = workload.synthetic_source_path('win32')
        self.assertEqual(value, 'C:/synthetic/conversations/session.jsonl')
        self.assertTrue(ntpath.isabs(value))

    def test_posix_uses_stable_absolute_fake_source(self):
        for platform in ['linux', 'darwin']:
            value = workload.synthetic_source_path(platform)
            self.assertEqual(value, '/synthetic/conversations/session.jsonl')
            self.assertTrue(posixpath.isabs(value))
