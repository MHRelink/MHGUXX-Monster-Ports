"""Inspect synthetic Git index entries without staging files."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import source_check


class SourceCheck(unittest.TestCase):
    def test_preview_shows_paths_and_deletions_without_content(self):
        diff = 'A\0ports/example/说明.md\0M\0tools/a.py\0D\0old\nname.md\0'.encode()
        index = '\0'.join(['100644 a 0\tports/example/说明.md', '100644 b 0\ttools/a.py', ''])
        output = io.StringIO()
        with patch.object(source_check, 'git', side_effect=[
                diff, index.encode(), b'first body', b'second body']) as git, redirect_stdout(output):
            source_check.main(['--preview'])
        self.assertEqual(git.call_args_list[0].args,
                         ('diff', '--cached', '--no-renames', '--name-status', '-z', '--'))
        self.assertEqual(output.getvalue().splitlines()[1:], [
            'A\t"ports/example/说明.md"', 'M\t"tools/a.py"', 'D\t"old\\nname.md"', 'Source file check passed'])

    def test_preview_still_checks_unchanged_index_files(self):
        index = b'100644 a 0\ttools/unchanged.py\0'
        output = io.StringIO()
        with patch.object(source_check, 'git', side_effect=[b'', index, b'bad\0data']), redirect_stdout(output):
            with self.assertRaisesRegex(SystemExit, 'tools/unchanged.py'):
                source_check.main(['--preview'])
        self.assertEqual(output.getvalue(), 'No staged changes.\n')

    def test_default_output_is_unchanged(self):
        output = io.StringIO()
        with patch.object(source_check, 'git', return_value=b'') as git, redirect_stdout(output):
            source_check.main([])
        git.assert_called_once_with('ls-files', '-s', '-z')
        self.assertEqual(output.getvalue(), 'Source file check passed\n')
