# coding-agent-bench

[![checks](https://github.com/lavshtyagi/coding-agent-bench/actions/workflows/checks.yml/badge.svg)](https://github.com/lavshtyagi/coding-agent-bench/actions/workflows/checks.yml)

Two benchmark tasks for AI coding agents. Each one takes a real open-source codebase, gives the agent a clear job, and grades the result with hidden tests. They use the [Harbor](https://docs.harborframework.com/tasks/overview) task format.

| Task | The agent must | Based on |
|---|---|---|
| [job-queue-crash-recovery](tasks/job-queue-crash-recovery) | Stop a Python task queue from losing a job when its worker is killed | [huey](https://github.com/coleifer/huey) |
| [python-to-cpp-port](tasks/python-to-cpp-port) | Rewrite a Python command line in C++ with exactly the same output | [python-tabulate](https://github.com/astanin/python-tabulate) |

## How each task is checked

A task is only useful if its score can be trusted. Every push runs these checks in Docker, five times each:

| Check | Must score | Why |
|---|---|---|
| The reference solution | 1 | The task can be solved, and the tests accept a right answer |
| The untouched code | 0 | The tests really measure the work |
| A deliberate cheat | 0 | Shortcuts do not pay |

Two more checks run each time:

- **Planted mistakes.** Six typical mistakes are put into each solution, one at a time. The hidden tests must catch every one.
- **Expected output.** The port's hidden cases are generated again from the original Python program and must not change.

See the [latest results](https://github.com/lavshtyagi/coding-agent-bench/actions/workflows/checks.yml). Each run has a summary table and its logs.

## Model results

**Not run yet.** I make no claim about how hard these tasks are for current models until real runs exist. The plan is five attempts per model, with notes on where each one fails. See [results](results).

## Run it yourself

You need Docker and Python 3.12 or newer.

```
pip install harbor==0.32.0
harbor run -p tasks/job-queue-crash-recovery -a oracle
harbor run -p tasks/job-queue-crash-recovery -a claude-code -m anthropic/MODEL -k 5
```

The first run uses the reference solution. The second runs a real agent and costs money.

## What is in the repository

```
tasks/<task>/instruction.md   what the agent sees
tasks/<task>/environment/     the codebase, at a fixed commit
tasks/<task>/solution/        the reference solution
tasks/<task>/tests/           the hidden tests and the grader
controls/                     the deliberate cheats
scripts/                      the checks
```

## How this was made

I did this work with the help of Claude, an AI assistant.
