#!/usr/bin/env python3
"""One backlog list. Every add, edit, close and read goes through here, so the format never drifts.

  backlog.py add --what "..." [--type App] [--details "..."] [--date 2026-01-31] [--force]
  backlog.py list [--type App] [--find words] [--all]
  backlog.py edit B7 [--what "..."] [--type App] [--details "..."]
  backlog.py close B7 --outcome "Shipped in PR #240"
  backlog.py patch csv-export      copy this checkout's uncommitted work, new files too, to backlog/csv-export.patch
  backlog.py check
  backlog.py where

Which file: --file, else $BACKLOG_FILE, else BACKLOG.md at the root of the git project
(the main checkout, even from a worktree), else ~/BACKLOG.md.
"""
import argparse
import contextlib
import datetime
import difflib
import os
import re
import subprocess
import sys
import tempfile
import time

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

HEAD = """# Backlog

Everything set aside for later, newest first. "Added" is the day it was set aside.
Written by the backlog skill: tell Claude "backlog it". IDs are never reused.
"""
OPEN = ['ID', 'Added', 'Type', 'What', 'Details']
DONE = ['ID', 'Added', 'Type', 'What', 'Closed', 'Outcome']
SIMILAR = 0.75


def fail(message):
    sys.exit(f'backlog: {message}')


def git(*args):
    try:
        out = subprocess.run(['git', *args], capture_output=True, text=True, encoding='utf-8')
    except OSError:
        return ''
    return out.stdout.strip() if out.returncode == 0 else ''


def save_patch(path, name):
    """Copies uncommitted work without touching it: a throwaway index stages everything, so new files count too."""
    if not re.fullmatch(r'[\w-]+', name):
        fail('name the patch with letters, numbers and dashes, such as csv-export')
    top, base = git('rev-parse', '--show-toplevel'), git('rev-parse', '--verify', 'HEAD')
    if not base:
        fail('there is no git commit here to compare with. Nothing was saved.')
    folder = os.path.join(os.path.dirname(path), 'backlog')
    skip = []
    for own in (path, folder):  # the list and its files are not the work
        inside = os.path.relpath(os.path.realpath(own), os.path.realpath(top)).replace(os.sep, '/')
        if not inside.startswith('..'):
            skip.append(f':(exclude,top,literal){inside}')
    with tempfile.TemporaryDirectory() as temp:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(temp, 'index'))

        def run(*args):
            out = subprocess.run(['git', '-C', top, *args], capture_output=True, env=env)
            if out.returncode:
                fail(f'git could not read the changes: {out.stderr.decode("utf-8", "replace").strip()}')
            return out.stdout
        run('read-tree', 'HEAD')
        run('add', '-A')
        diff = run('diff', '--cached', '--binary', '--no-color', '--no-ext-diff', 'HEAD', '--', '.', *skip)
    if not diff:
        fail('there is no uncommitted work here. Nothing was saved.')
    os.makedirs(folder, exist_ok=True)
    branch = git('branch', '--show-current') or 'no branch'
    file = os.path.join(folder, f'{name}.patch')
    with open(file, 'wb') as f:
        f.write(f'Uncommitted work from branch {branch}, on top of commit {base}.\n'
                f'To bring it back: check out that commit, then run git apply on this file.\n\n'.encode() + diff)
    files = len(re.findall(rb'^diff --git ', diff, re.M))
    print(f'backlog/{name}.patch saved: {files} file{"" if files == 1 else "s"}, branch {branch}, commit {base[:9]}\nin {folder}')


def main_checkout():
    """The project's main folder. A worktree has its own, and is deleted one day, so its list would go with it."""
    first = git('worktree', 'list', '--porcelain').split('\n\n')[0].splitlines()
    path = first[0][len('worktree '):] if first else ''
    # A bare repo has no main folder to put it in, and a submodule's is git's own folder.
    if 'bare' in first or '/.git/' in path.replace('\\', '/') + '/':
        path = git('rev-parse', '--show-toplevel')
    return path if os.path.isdir(path) else None


def default_file():
    named = os.environ.get('BACKLOG_FILE')
    if named:
        return os.path.abspath(os.path.expanduser(named))
    return os.path.join(main_checkout() or os.path.expanduser('~'), 'BACKLOG.md')


@contextlib.contextmanager
def only_writer(path):
    """Sessions run side by side. One at a time in here, so two adds never take the same ID."""
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        fail(f'the folder {folder} does not exist. Nothing was saved.')
    if fcntl:
        handle = os.open(folder, os.O_RDONLY)
        try:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield
        finally:
            os.close(handle)
        return
    lock, deadline = f'{path}.lock', time.monotonic() + 15
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
            break
        except (FileExistsError, PermissionError):
            if time.monotonic() > deadline:
                fail(f'another session is still writing. If none is, delete {lock} and try again.')
            time.sleep(0.05)
    try:
        yield
    finally:
        os.remove(lock)


def clean(text):
    return re.sub(r'\s+', ' ', text or '').strip()


def cells(line):
    return [c.strip().replace('\\|', '|') for c in re.split(r'(?<!\\)\|', line.strip())[1:-1]]


def table(columns, rows):
    lines = [[c.replace('|', '\\|') for c in row] for row in [columns] + rows]
    lines.insert(1, ['---'] * len(columns))
    return '\n'.join('| ' + ' | '.join(row) + ' |' for row in lines)


def number(row):
    return int(row[0][1:])


def read(path):
    """The two tables. Stops on anything it cannot read, so an edit made by hand is never silently dropped."""
    if not os.path.exists(path):
        return [], []
    with open(path, encoding='utf-8') as f:
        text = f.read()
    m = re.search(r'^## Open$(.*?)^## Done or dropped$(.*)\Z', text, re.S | re.M)
    if not m:
        fail(f'{path} is not a list this skill wrote: it has no "## Open" and "## Done or dropped" headings. '
             'Nothing was changed.')
    tables = []
    for body, columns in ((m[1], OPEN), (m[2], DONE)):
        rows = []
        for line in body.splitlines():
            line = line.strip()
            if not line or line == 'Nothing yet.' or re.fullmatch(r'\|[-| :]+\|', line) or cells(line) == columns:
                continue
            row = cells(line)
            if len(row) != len(columns) or not re.fullmatch(r'B\d+', row[0]):
                fail(f'cannot read this line in {path}, so nothing was changed: {line[:160]}')
            rows.append(row)
        tables.append(rows)
    return tables[0], tables[1]


def problems(open_rows, done_rows):
    found, seen = [], set()
    for row in open_rows + done_rows:
        if row[0] in seen:
            found.append(f'{row[0]} appears twice')
        seen.add(row[0])
        try:
            datetime.datetime.strptime(row[1], '%Y-%m-%d')
        except ValueError:
            found.append(f'{row[0]}: the date "{row[1]}" is not YYYY-MM-DD')
        if not row[3]:
            found.append(f'{row[0]}: it does not say what it is')
    return found


def write(path, open_rows, done_rows):
    bad = problems(open_rows, done_rows)
    if bad:
        fail('; '.join(bad) + '. Nothing was changed.')
    open_rows.sort(key=lambda r: (r[1], number(r)), reverse=True)
    done_rows.sort(key=lambda r: (r[4], number(r)), reverse=True)
    parts = [HEAD, '## Open\n', table(OPEN, open_rows) if open_rows else 'Nothing yet.',
             '\n## Done or dropped\n', table(DONE, done_rows) if done_rows else 'Nothing yet.']
    draft = f'{path}.{os.getpid()}.tmp'
    with open(draft, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts) + '\n')
    os.replace(draft, path)


def spelled_as_before(kind, rows):
    """"app" joins the "App" already on the list, so one type never becomes two."""
    kind = clean(kind) or 'General'
    return next((r[2] for r in rows if r[2].lower() == kind.lower()), kind)


def find(rows, wanted):
    row = next((r for r in rows if r[0].lower() == wanted.lower()), None)
    return row or fail(f'{wanted} is not on the open list')


def arguments():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--file', help='use this list')
    commands = p.add_subparsers(dest='command', required=True)
    a = commands.add_parser('add')
    a.add_argument('--what', required=True)
    a.add_argument('--type', default='')
    a.add_argument('--details', default='')
    a.add_argument('--date', default=datetime.date.today().isoformat())
    a.add_argument('--force', action='store_true', help='add it even though something similar is listed')
    show = commands.add_parser('list')
    show.add_argument('--type', default='')
    show.add_argument('--find', default='')
    show.add_argument('--all', action='store_true', help='closed ones too')
    e = commands.add_parser('edit')
    e.add_argument('id')
    e.add_argument('--what')
    e.add_argument('--type')
    e.add_argument('--details')
    c = commands.add_parser('close')
    c.add_argument('id')
    c.add_argument('--outcome', required=True)
    patch = commands.add_parser('patch')
    patch.add_argument('name')
    commands.add_parser('check')
    commands.add_parser('where')
    return p.parse_args()


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8')
    args = arguments()
    path = os.path.abspath(os.path.expanduser(args.file)) if args.file else default_file()
    if args.command == 'where':
        print(path)
        return
    if args.command == 'patch':
        if not os.path.isdir(os.path.dirname(path)):
            fail(f'the folder {os.path.dirname(path)} does not exist. Nothing was saved.')
        save_patch(path, args.name)
        return
    with only_writer(path):
        open_rows, done_rows = read(path)
        everything = open_rows + done_rows
        if args.command == 'add':
            what = clean(args.what)
            twin = next((r for r in open_rows if difflib.SequenceMatcher(None, what.lower(), r[3].lower()).ratio() > SIMILAR), None)
            if twin and not args.force:
                fail(f'{twin[0]} already says "{twin[3]}" (added {twin[1]}). Use --force if this is a different thing.')
            row = [f'B{max([number(r) for r in everything] or [0]) + 1}', args.date,
                   spelled_as_before(args.type, everything), what, clean(args.details)]
            open_rows.append(row)
            write(path, open_rows, done_rows)
            print(f'{row[0]} added {row[1]} [{row[2]}] {row[3]}\nin {path}')
        elif args.command == 'edit':
            row = find(open_rows, args.id)
            if args.what is not None:
                row[3] = clean(args.what)
            if args.type is not None:
                row[2] = spelled_as_before(args.type, [r for r in everything if r is not row])
            if args.details is not None:
                row[4] = clean(args.details)
            write(path, open_rows, done_rows)
            print(' | '.join(row))
        elif args.command == 'close':
            row = find(open_rows, args.id)
            open_rows.remove(row)
            done_rows.append(row[:4] + [datetime.date.today().isoformat(), clean(args.outcome)])
            write(path, open_rows, done_rows)
            print(f'{row[0]} closed: {row[3]}')
        elif args.command == 'list':
            words = args.find.lower().split()
            rows = [r for r in (everything if args.all else open_rows)
                    if (not args.type or r[2].lower() == args.type.lower())
                    and all(w in ' '.join(r).lower() for w in words)]
            for r in rows:
                print(' | '.join(r))
            print(f'{len(rows)} shown, {len(open_rows)} open, {len(done_rows)} closed, in {path}')
        else:
            bad = problems(open_rows, done_rows)
            print('\n'.join(bad) if bad else f'ok: {len(open_rows)} open, {len(done_rows)} closed, in {path}')
            sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
