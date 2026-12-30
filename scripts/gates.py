"""Run one score check with Harbor and fail if any attempt scores wrongly.

Usage: python scripts/gates.py TASK CONTROL [ATTEMPTS]

CONTROL is one of:
  correct    the reference solution, which must score 1
  untouched  no change at all, which must score 0
  cheat      a deliberate cheat from controls/, which must score 0
"""
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXPECTED = {'correct': 1.0, 'untouched': 0.0, 'cheat': 0.0}


def main(task, control, attempts='5'):
    source = ROOT / 'tasks' / task
    jobs = ROOT / 'jobs' / ('%s-%s' % (task, control))
    shutil.rmtree(jobs, ignore_errors=True)
    if control == 'cheat':
        # The same task, with the cheat in place of the solution.
        copy = ROOT / 'build' / 'cheat' / task
        shutil.rmtree(copy, ignore_errors=True)
        shutil.copytree(source, copy)
        shutil.rmtree(copy / 'solution')
        shutil.copytree(ROOT / 'controls' / task, copy / 'solution')
        source = copy
    agent = 'nop' if control == 'untouched' else 'oracle'
    subprocess.run(['harbor', 'run', '-p', str(source), '-a', agent,
                    '-k', attempts, '-n', '2', '-o', str(jobs), '-y'],
                   check=True)

    rewards = [float(p.read_text()) for p in
               sorted(jobs.glob('**/verifier/reward.txt'))]
    expected = EXPECTED[control]
    ok = len(rewards) == int(attempts) and all(r == expected for r in rewards)
    line = '| %s | %s | %g | %s | %s |' % (
        task, control, expected, ' '.join('%g' % r for r in rewards) or 'none',
        'pass' if ok else '**FAIL**')
    print(line)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as fh:
            fh.write('| Task | Control | Must score | Scores | Result |\n'
                     '|---|---|---|---|---|\n%s\n' % line)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
