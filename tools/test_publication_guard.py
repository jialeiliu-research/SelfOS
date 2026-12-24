"""Synthetic end-to-end regressions for staged and historical publication scans."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('guard',Path(__file__).with_name('publication_guard.py'))
guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
class PublicationGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.git('init','-q');self.git('config','user.name','Synthetic Author');self.git('config','user.email','author@example.invalid');self.git('config','commit.gpgsign','false')
    def tearDown(self):self.temp.cleanup()
    def git(self,*args):return subprocess.check_output(['git','-C',str(self.root),*args],stderr=subprocess.DEVNULL)
    def write(self,name,text):
        path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text,encoding='utf8');self.git('add',name)
    def test_safe_staged_and_history(self):
        self.write('README.md','Synthetic public example');self.assertEqual(guard.scan_staged(self.root),[]);self.git('commit','-qm','Synthetic safe fixture');self.assertEqual(guard.scan_history(root=self.root),[])
    def test_removed_private_file_remains_blocked_in_history(self):
        self.write('vault/PROFILE.md','Synthetic private fixture');self.git('commit','-qm','Synthetic history fixture');self.git('rm','vault/PROFILE.md');self.write('README.md','Safe current tree');self.git('commit','-qm','Remove synthetic private fixture');self.assertEqual(guard.scan_tree('HEAD',root=self.root),[]);self.assertTrue(guard.scan_history(root=self.root))
    def test_credential_and_binary_are_blocked(self):
        marker='-----BEGIN '+'PRIVATE KEY-----';self.assertTrue(guard.scan_file('example.txt',marker.encode()));self.assertTrue(guard.scan_file('source.py',b'abc\0def'));self.assertTrue(guard.scan_file('photo.png',b'synthetic'))
    def test_private_extra_policy_and_invalid_policy(self):
        with patch.dict(os.environ,{'PUBLICATION_FORBIDDEN_TEXT':'["synthetic forbidden phrase"]'}):self.assertTrue(guard.scan_file('README.md',b'SYNTHETIC FORBIDDEN PHRASE'))
        with patch.dict(os.environ,{'PUBLICATION_FORBIDDEN_TEXT':'{}'}):
            with self.assertRaises(ValueError):guard.scan_file('README.md',b'safe')
    def test_symlink_tree_is_blocked(self):
        self.write('README.md','Synthetic safe file');self.git('commit','-qm','Synthetic fixture');sha=subprocess.check_output(['git','-C',str(self.root),'hash-object','-w','--stdin'],input=b'outside')
        tree=subprocess.check_output(['git','-C',str(self.root),'mktree'],input=b'120000 blob '+sha.strip()+b'\tlink\n').strip().decode();self.assertTrue(guard.scan_tree(tree,root=self.root))
if __name__=='__main__':unittest.main()
