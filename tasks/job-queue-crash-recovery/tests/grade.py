"""Grade a submitted `huey` package: exit code 0 only if every check passes.

Usage: python grade.py SUBMITTED_PACKAGE OUTPUT_DIR

An exit code alone is not trusted. The submitted code runs inside the test
process, so it could end that process early with a success code. Each suite must
also leave a report showing that the expected number of tests really passed.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

TESTS = os.path.dirname(os.path.abspath(__file__))
UPSTREAM = ['api', 'consumer', 'crontab', 'immediate', 'priority', 'registry',
            'serializer', 'signals', 'sql_huey', 'storage', 'utils', 'wrappers']
# "process" workers need fork(), so two hidden tests only run on Linux.
HIDDEN_COUNT = 30 if os.name == 'posix' else 28
UPSTREAM_MINIMUM = 200


def run_suite(name, work, paths, output, minimum, skip=''):
    report = os.path.join(tempfile.mkdtemp(), 'report.xml')
    command = [sys.executable, '-m', 'pytest', '-q', '-rf',
               '-p', 'no:cacheprovider', '-c', os.path.join(TESTS, 'pytest.ini'),
               '--rootdir', TESTS, '--confcutdir', os.path.dirname(paths[0]),
               '--junitxml', report] + paths
    if skip:
        command += ['-k', skip]
    env = dict(os.environ, PYTHONPATH=work, PYTHONDONTWRITEBYTECODE='1')
    with open(os.path.join(output, name + '.log'), 'w') as log:
        try:
            code = subprocess.run(command, cwd=tempfile.mkdtemp(), env=env,
                                  stdout=log, stderr=subprocess.STDOUT,
                                  timeout=270).returncode
        except subprocess.TimeoutExpired:
            code = 'timeout'
    counts = dict(tests=0, failures=0, errors=0, skipped=0)
    if os.path.exists(report):
        for suite in ET.parse(report).getroot().iter('testsuite'):
            for key in counts:
                counts[key] += int(suite.get(key, 0))
    passed = (counts['tests'] - counts['failures'] - counts['errors'] -
              counts['skipped'])
    ok = (code == 0 and passed >= minimum and not counts['failures'] and
          not counts['errors'])
    return dict(suite=name, ok=ok, exit_code=code, passed=passed,
                required=minimum, **counts)


def main(package, output):
    os.makedirs(output, exist_ok=True)
    work = tempfile.mkdtemp()
    target = os.path.join(work, 'huey')
    if not os.path.isfile(os.path.join(package, '__init__.py')):
        print('No huey package was submitted.')
        return 1
    shutil.copytree(package, target)
    # The original tests, not the agent's copy of them.
    shutil.rmtree(os.path.join(target, 'tests'), ignore_errors=True)
    shutil.copytree(os.path.join(TESTS, 'upstream_tests'),
                    os.path.join(target, 'tests'))

    # Only for trying the grader outside Linux, where some of huey's own tests
    # cannot pass. It is never set in the task's container.
    skip = os.environ.get('GRADE_UPSTREAM_SKIP', '')
    results = [
        run_suite('hidden', work,
                  [os.path.join(TESTS, 'test_crash_recovery.py')],
                  output, HIDDEN_COUNT),
        run_suite('upstream', work,
                  [os.path.join(target, 'tests', 'test_%s.py' % n)
                   for n in UPSTREAM], output, UPSTREAM_MINIMUM, skip),
    ]
    with open(os.path.join(output, 'results.json'), 'w') as fh:
        json.dump(results, fh, indent=2)
    for result in results:
        print(result)
    return 0 if all(r['ok'] for r in results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))
