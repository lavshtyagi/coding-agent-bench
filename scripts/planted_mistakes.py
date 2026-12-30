"""Plant typical mistakes in each solution and check that the tests notice.

Usage: python scripts/planted_mistakes.py [queue|port]

Needs pytest, redis and peewee for the queue, and g++ for the port (set CXX to
use another compiler). Docker is not needed.
"""
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUEUE = ROOT / 'tasks' / 'job-queue-crash-recovery'
PORT = ROOT / 'tasks' / 'python-to-cpp-port'

QUEUE_MISTAKES = {
    'none (the solution)': None,
    'an old receipt still works after redelivery': (
        'storage.py', 'receipt = uuid.uuid4().hex', 'receipt = str(tid)'),
    'a long task is not renewed while it runs': (
        'consumer.py', 'with self.keep_reserved(task):', 'if True:'),
    'renewal never stops after an interrupted task': (
        'consumer.py',
        '        try:\n            yield\n        finally:\n'
        '            finished.set()\n            thread.join()\n',
        '        yield\n        if task.receipt is not None:\n'
        '            finished.set()\n            thread.join()\n'),
    'two processes can upgrade an old database at once': (
        'storage.py',
        "        with self.db(commit=True, close=True) as curs:\n"
        "            curs.execute('pragma table_info(task)')\n"
        "            columns = set(row[1] for row in curs.fetchall())\n",
        "        with self.db() as curs:\n"
        "            curs.execute('pragma table_info(task)')\n"
        "            columns = set(row[1] for row in curs.fetchall())\n"
        "        with self.db(commit=True, close=True) as curs:\n"),
    'flush leaves tasks that are being worked on': (
        'storage.py', "'delete from task where queue=?', (self.name,)",
        "'delete from task where queue=?' + ('' if self.visibility_timeout is"
        " None else ' and visible_at is null'), (self.name,)"),
    'the quick check ignores held tasks when counting': (
        'storage.py',
        "        where, params = self._waiting()\n"
        "        return self.sql('select count(id) from task where %s' % where,",
        "        where, params = 'queue = ?', (self.name,)\n"
        "        return self.sql('select count(id) from task where %s' % where,"),
}

PORT_MISTAKES = {
    'none (the solution)': None,
    'width is counted in bytes, not characters': (
        'return std::count_if(s.begin(), s.end(), [](char c) '
        '{ return (c & 0xC0) != 0x80; });', 'return s.size();'),
    '1_000 is not seen as a number': (
        "if (i < s.size() && s[i] == '_' && digit(s, i + 1)) ++i;",
        'if (false) ++i;'),
    'a number that overflows is still a number': (
        'return low == "inf" || low == "-inf" || low == "nan";', 'return true;'),
    'an empty cell gets a line of its own': (
        'if (out.back().empty()) out.pop_back();', ''),
    'centred text leans the wrong way': (
        "std::string(extra / 2, ' ') + s + std::string(extra - extra / 2, ' ')",
        "std::string(extra - extra / 2, ' ') + s + std::string(extra / 2, ' ')"),
    'missing headers are added on the wrong side': (
        'headers.insert(headers.begin(), columns - headers.size(), "");',
        'headers.resize(columns);'),
}


def plant(text, change):
    old, new = change
    assert text.count(old) == 1, 'the solution changed: %r' % old
    return text.replace(old, new)


def apply_patch(folder):
    subprocess.run(['git', '-c', 'core.autocrlf=false', 'apply',
                    '--whitespace=nowarn',
                    str(QUEUE / 'solution' / 'fix.patch')],
                   cwd=folder, check=True,
                   env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(folder.parent)))


def queue_result(item):
    name, change = item
    folder = pathlib.Path(tempfile.mkdtemp()) / 'huey'
    shutil.copytree(QUEUE / 'environment' / 'huey', folder)
    apply_patch(folder)
    if change:
        path = folder / 'huey' / change[0]
        path.write_bytes(plant(path.read_bytes().decode(), change[1:]).encode())
    done = subprocess.run(
        [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
         str(QUEUE / 'tests' / 'test_crash_recovery.py')],
        cwd=folder, capture_output=True, text=True,
        env=dict(os.environ, PYTHONPATH=str(folder)))
    failed = re.search(r'(\d+) failed', done.stdout)
    passed = re.search(r'(\d+) passed', done.stdout)
    assert passed, done.stdout + done.stderr
    return name, int(failed.group(1)) if failed else 0


def port_result(item):
    name, change = item
    sys.path.insert(0, str(PORT / 'tests'))
    import grade
    with open(PORT / 'tests' / 'cases.json', encoding='utf-8') as fh:
        cases = json.load(fh)
    if os.name == 'nt':
        # Windows changes line endings, and its command line loses accents.
        cases = [dict(c, stdout=c['stdout'].replace('\n', '\r\n'))
                 for c in cases if all(a.isascii() for a in c['args'])]
    text = (PORT / 'solution' / 'port' / 'tabulate.cpp').read_text('utf-8')
    folder = pathlib.Path(tempfile.mkdtemp())
    source, program = folder / 'tabulate.cpp', folder / 'tabulate.exe'
    source.write_text(plant(text, change) if change else text, 'utf-8')
    compiler = shlex.split(os.environ.get('CXX', 'g++'))
    subprocess.run(compiler + ['-std=c++17', '-O1', '-o', str(program),
                               str(source)], check=True)
    return name, len(grade.compare([str(program)], cases))


def main(which=('queue', 'port')):
    ok = True
    for kind in which:
        mistakes, check, unit = {
            'queue': (QUEUE_MISTAKES, queue_result, 'tests'),
            'port': (PORT_MISTAKES, port_result, 'cases')}[kind]
        lines = ['| Planted mistake (%s) | Failing %s |' % (kind, unit), '|---|---|']
        with ThreadPoolExecutor(4) as pool:
            for name, failures in pool.map(check, mistakes.items()):
                ok &= (failures == 0) == (mistakes[name] is None)
                lines.append('| %s | %d |' % (name, failures))
        table = '\n'.join(lines) + '\n'
        print(table)
        if os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as fh:
                fh.write(table + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:] or ('queue', 'port')))
