import os
import re
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts', 'backlog.py')


class Backlog(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = os.path.realpath(folder.name)
        self.file = os.path.join(self.folder, 'BACKLOG.md')

    def command(self, *args):
        return [sys.executable, SCRIPT, '--file', self.file, *args]

    def run_it(self, *args, ok=True):
        r = subprocess.run(self.command(*args), capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def text(self):
        with open(self.file, encoding='utf-8') as f:
            return f.read()

    def test_add_list_edit_close(self):
        self.run_it('add', '--what', 'Export as CSV', '--type', 'App', '--date', '2026-03-09')
        self.run_it('add', '--what', 'Write the newsletter emails', '--type', 'Growth', '--date', '2026-02-27')
        self.assertIn('B1 | 2026-03-09 | App | Export as CSV', self.run_it('list'))
        self.assertLess(self.text().index('B1'), self.text().index('B2'), 'newest first')
        self.assertIn('1 shown', self.run_it('list', '--find', 'csv'))
        self.assertIn('PR #4', self.run_it('edit', 'b1', '--details', 'PR #4'))
        self.run_it('close', 'B1', '--outcome', 'Shipped')
        self.assertNotIn('CSV', self.run_it('list'))
        self.assertIn('Shipped', self.run_it('list', '--all'))

    def test_ids_are_never_reused(self):
        self.run_it('add', '--what', 'First')
        self.run_it('close', 'B1', '--outcome', 'done')
        self.assertIn('B2 added', self.run_it('add', '--what', 'Second'))

    def test_near_duplicate_is_refused_unless_forced(self):
        self.run_it('add', '--what', 'Fix the login redirect')
        self.assertIn('B1 already says', self.run_it('add', '--what', 'fix the login redirects', ok=False))
        self.run_it('add', '--what', 'fix the login redirects', '--force')

    def test_awkward_text_survives(self):
        self.run_it('add', '--what', 'Use a || b\nand “quotes” ✓', '--details', 'x | y')
        self.run_it('add', '--what', 'Something else entirely')
        self.assertIn('Use a || b and “quotes” ✓ | x | y', self.run_it('list'))

    def test_one_type_keeps_one_spelling(self):
        self.run_it('add', '--what', 'One', '--type', 'App')
        self.assertIn('[App]', self.run_it('add', '--what', 'Another thing', '--type', 'app'))

    def test_bad_input_changes_nothing(self):
        self.run_it('add', '--what', 'One')
        before = self.text()
        self.run_it('add', '--what', 'Two', '--date', '14/03/2026', ok=False)
        self.run_it('add', '--what', '  ', ok=False)
        self.run_it('edit', 'B1', '--what', '', ok=False)
        self.run_it('close', 'B9', '--outcome', 'x', ok=False)
        self.assertEqual(self.text(), before)

    def test_a_line_it_cannot_read_stops_it(self):
        self.run_it('add', '--what', 'One')
        broken = self.text().replace('## Done', 'my own note\n\n## Done')
        with open(self.file, 'w', encoding='utf-8') as f:
            f.write(broken)
        self.assertIn('my own note', self.run_it('add', '--what', 'Two things', ok=False))
        self.assertEqual(self.text(), broken)

    def test_someone_elses_backlog_file_is_left_alone(self):
        with open(self.file, 'w', encoding='utf-8') as f:
            f.write('# Backlog\n- my own list\n')
        self.assertIn('not a list this skill wrote', self.run_it('add', '--what', 'One', ok=False))
        self.assertEqual(self.text(), '# Backlog\n- my own list\n')

    def test_sessions_adding_at_once(self):
        jobs = [subprocess.Popen(self.command('add', '--force', '--what', f'Item {n}'), stdout=subprocess.DEVNULL)
                for n in range(10)]
        self.assertEqual([j.wait() for j in jobs], [0] * 10)
        self.assertEqual(sorted(map(int, re.findall(r'^\| B(\d+)', self.text(), re.M))), list(range(1, 11)))
        self.assertEqual(os.listdir(self.folder), ['BACKLOG.md'], 'nothing left behind')

    def where(self, cwd, **env):
        full = {k: v for k, v in os.environ.items() if k != 'BACKLOG_FILE' and not k.startswith('GIT_')}
        full.update(env)
        r = subprocess.run([sys.executable, SCRIPT, 'where'], cwd=cwd, env=full, capture_output=True, text=True, encoding='utf-8')
        return os.path.realpath(r.stdout.strip())

    def test_which_file(self):
        project, tree, sub = (os.path.join(self.folder, n) for n in ('project', 'tree', os.path.join('project', 'src')))
        os.makedirs(sub)
        git = ['git', '-C', project, '-c', 'user.name=t', '-c', 'user.email=t@example.com']
        for args in (['init', '-q'], ['commit', '-q', '--allow-empty', '-m', 'x'], ['worktree', 'add', '-q', tree]):
            subprocess.run(git + args, check=True, capture_output=True)
        want = os.path.realpath(os.path.join(project, 'BACKLOG.md'))
        self.assertEqual(self.where(sub), want)
        self.assertEqual(self.where(tree), want, 'a worktree uses the main checkout')
        self.assertEqual(self.where(tree, BACKLOG_FILE=self.file), os.path.realpath(self.file))
        self.assertEqual(self.where(self.folder), os.path.realpath(os.path.expanduser('~/BACKLOG.md')))

    def test_patch_brings_back_all_uncommitted_work(self):
        def git(where, *args):
            return subprocess.run(['git', '-C', where, '-c', 'user.name=t', '-c', 'user.email=t@example.com', *args],
                                  check=True, capture_output=True).stdout

        def put(folder, name, data):
            os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
            with open(os.path.join(folder, name), 'wb') as f:
                f.write(data)

        def patch(cwd, name):
            return subprocess.run([sys.executable, SCRIPT, 'patch', name], cwd=cwd, capture_output=True, text=True,
                                  encoding='utf-8', env={k: v for k, v in os.environ.items() if k != 'BACKLOG_FILE'})
        project, tree, clean = (os.path.join(self.folder, n) for n in ('project', 'tree', 'clean'))
        os.makedirs(project)
        git(project, 'init', '-q')
        git(project, 'config', 'core.autocrlf', 'false')  # Windows would rewrite the line endings
        put(project, 'a.txt', b'one\n')
        put(project, '.gitignore', b'.env\n')
        git(project, 'add', '-A')
        git(project, 'commit', '-q', '-m', 'x')
        git(project, 'worktree', 'add', '-q', tree, '-b', 'feature')
        self.assertIn('no uncommitted work', patch(tree, 'nothing').stderr)
        put(tree, 'a.txt', b'one\ntwo\n')
        put(tree, 'src/new file.bin', bytes(range(256)))
        put(tree, '.env', b'SECRET=1\n')
        before = git(tree, 'status', '--porcelain')
        out = patch(os.path.join(tree, 'src'), 'feature')
        self.assertIn('2 files, branch feature', out.stdout, out.stderr)
        self.assertEqual(git(tree, 'status', '--porcelain'), before, 'the work and its index are untouched')
        saved = os.path.join(project, 'backlog', 'feature.patch')
        with open(saved, 'rb') as f:
            self.assertNotIn(b'SECRET', f.read())
        git(project, 'worktree', 'add', '-q', clean, '-b', 'again', 'feature')
        git(clean, 'apply', saved)
        for name in ('a.txt', 'src/new file.bin'):
            with open(os.path.join(tree, name), 'rb') as x, open(os.path.join(clean, name), 'rb') as y:
                self.assertEqual(x.read(), y.read())
        self.assertIn('no uncommitted work', patch(project, 'main').stderr, 'the backlog itself is not the work')
        self.assertNotEqual(patch(tree, '../oops').returncode, 0)

    def test_a_submodule_uses_its_own_folder(self):
        def run(*args):
            subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'protocol.file.allow=always', *args],
                           check=True, capture_output=True, cwd=self.folder)
        for name in ('library', 'project'):
            run('init', '-q', name)
            run('-C', name, 'commit', '-q', '--allow-empty', '-m', 'x')
        run('-C', 'project', 'submodule', 'add', '-q', os.path.join(self.folder, 'library'), 'library')
        inside = os.path.join(self.folder, 'project', 'library')
        self.assertEqual(self.where(inside), os.path.realpath(os.path.join(inside, 'BACKLOG.md')))


if __name__ == '__main__':
    unittest.main()
