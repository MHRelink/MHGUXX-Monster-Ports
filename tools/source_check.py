"""Check Git's index, including forced additions. This does not determine ownership."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
EXACT = {'LICENSE', '.gitignore', '.gitattributes', '.github/workflows/registry.yml', '.githooks/pre-commit',
         'ports/black-gravios/xianjue.json', 'menu/INSTALL.txt', 'menu/mod.ini', 'requirements.txt',
         'ports/stygian-zinogre/arm_clock.s', 'ports/stygian-zinogre/charge.s',
         'ports/stygian-zinogre/turn.s', 'tools/modern/requirements.txt',
         'tools/modern/writer/Cargo.toml', 'tools/modern/writer/Cargo.lock',
         'tools/modern/writer/src/main.rs'}
EXCLUDED = {'04_assets', 'romfs', 'exefs', 'vendor', 'sdk', 'saves', 'runtime_mods', '.venv'}
PRIVATE = re.compile(r'(?i)(?:[a-z]:[\\/](?:users|aaagpt|gumod|program files)[\\/]|'
                     r'/home/[a-z0-9_.-]+/|-----BEGIN [A-Z ]*PRIVATE KEY-----|'
                     r'gh[pousr]_[a-z0-9]{30,}|github_pat_[a-z0-9_]{40,})')


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def preview():
    # Show both paths of a rename as deletion and addition, regardless of Git config.
    raw = git('diff', '--cached', '--no-renames', '--name-status', '-z', '--')
    if not raw:
        print('No staged changes.')
        return
    fields = iter(raw.decode('utf-8').removesuffix('\0').split('\0'))
    print('Staged changes (A add, M modify, D delete):')
    for status, path in zip(fields, fields, strict=True):
        print(status, json.dumps(path, ensure_ascii=False), sep='\t')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', action='store_true',
                        help='also list staged paths and statuses, including deletions')
    if parser.parse_args(argv).preview:
        preview()

    files = git('ls-files', '-s', '-z').decode('utf-8').split('\0')
    errors = []
    for line in filter(None,files):
        entry, path = line.split('\t', 1)
        mode, obj, stage = entry.split()
        file = PurePosixPath(path)
        allowed = (path in EXACT or file.suffix == '.md' or
                   re.fullmatch(r'ports/[a-z0-9_.-]+/port\.json',path) or
                   re.fullmatch(r'weapons/[a-z0-9_.-]+/(weapon|content)\.json',path) or
                   (file.parts[0] in {'menu','ports','tools','tests','weapons'} and
                    file.suffix in {'.c','.h','.inc','.py'}))
        if (not allowed or any(t.lower() in EXCLUDED for t in file.parts) or
                mode not in ('100644','100755') or stage != '0'):
            errors.append(path)
            continue
        raw = git('cat-file','blob',obj)
        try:
            text = raw.decode('utf8')
        except UnicodeError:
            errors.append(path)
            continue
        if len(raw)>512*1024 or b'\0' in raw or PRIVATE.search(text):
            errors.append(path)
    if errors:
        sys.exit("Review unsupported or private files before committing:\n" + "\n".join(errors))
    print("Source file check passed")


if __name__ == '__main__':
    main()
