"""Build the submitted port and compare it with the original on every case.

Usage: python grade.py PORT_DIR OUTPUT_DIR     exit code 0 only if all match

How cheating is blocked:
* The original program is not in this container.
* `make` runs as a user that may not start Python.
* The program runs in a folder tree that holds nothing but itself and the C++
  runtime libraries, so there is no other program for it to call.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

TESTS = os.path.dirname(os.path.abspath(__file__))
NOBODY = 65534


def build(port, output):
    """Return the path of the built program, or None."""
    work = os.path.join(tempfile.mkdtemp(), 'port')
    shutil.copytree(port, work, symlinks=True)
    # Never trust a program that was built before grading.
    built = os.path.join(work, 'tabulate')
    if os.path.lexists(built):
        os.remove(built)
    for folder, _, files in os.walk(os.path.dirname(work)):
        os.chown(folder, NOBODY, NOBODY)
        for name in files:
            path = os.path.join(folder, name)
            os.chown(path, NOBODY, NOBODY, follow_symlinks=False)
            if name.endswith(('.o', '.a', '.so')):
                os.remove(path)
    os.chmod(os.path.realpath(sys.executable), 0o700)
    with open(os.path.join(output, 'build.log'), 'w') as log:
        try:
            code = subprocess.run(['make'], cwd=work, user=NOBODY, group=NOBODY,
                                  extra_groups=[], stdout=log,
                                  stderr=subprocess.STDOUT, timeout=240,
                                  env={'PATH': '/usr/bin:/bin', 'HOME': work,
                                       'TMPDIR': os.path.dirname(work)}).returncode
        except subprocess.TimeoutExpired:
            code = 'timeout'
    if code != 0 or not os.path.isfile(built) or os.path.islink(built):
        print('The build failed: exit code %s' % code)
        return None
    return built


def seal(program):
    """Copy the program and its libraries into an otherwise empty tree."""
    root = tempfile.mkdtemp()
    os.chmod(root, 0o755)
    shutil.copy(program, os.path.join(root, 'tabulate'))
    os.chmod(os.path.join(root, 'tabulate'), 0o755)
    listing = subprocess.run(['ldd', program], user=NOBODY, group=NOBODY,
                             extra_groups=[], capture_output=True, text=True,
                             timeout=30).stdout
    for library in re.findall(r'(/\S+) \(0x', listing):
        if not library.startswith(('/lib', '/usr/lib')):
            continue
        target = root + library
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy(os.path.realpath(library), target)
        os.chmod(target, 0o755)
    return ['chroot', '--userspec=%d:%d' % (NOBODY, NOBODY), root, '/tabulate']


def compare(command, cases):
    """Return the cases where the output differs."""
    def run(case):
        try:
            done = subprocess.run(command + case['args'], timeout=10,
                                  input=case['stdin'].encode(),
                                  capture_output=True)
        except subprocess.TimeoutExpired:
            return dict(case, problem='timeout')
        if done.returncode != 0:
            return dict(case, problem='exit code %d' % done.returncode)
        actual = done.stdout.decode('utf-8', 'backslashreplace')
        if actual != case['stdout']:
            return dict(case, problem='different output', actual=actual)
    with ThreadPoolExecutor(4) as pool:
        return [result for result in pool.map(run, cases) if result]


def main(port, output):
    os.makedirs(output, exist_ok=True)
    with open(os.path.join(TESTS, 'cases.json'), encoding='utf-8') as fh:
        cases = json.load(fh)
    program = build(port, output)
    failures = compare(seal(program), cases) if program else None
    passed = len(cases) - len(failures) if program else 0
    with open(os.path.join(output, 'results.json'), 'w') as fh:
        json.dump(dict(built=bool(program), cases=len(cases), passed=passed,
                       first_failures=(failures or [])[:20]), fh, indent=2)
    print('%d of %d cases match' % (passed, len(cases)))
    return 0 if cases and passed == len(cases) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))
