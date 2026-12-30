# Python to C++ port

**Codebase:** [python-tabulate](https://github.com/astanin/python-tabulate), at commit [`d3bb033`](https://github.com/astanin/python-tabulate/commit/d3bb0339a53c7230758cae92b0c77a37f0e70690) (MIT)

**The job:** write a C++ version of its command line that prints exactly the same bytes. The full brief is in [instruction.md](instruction.md).

## Why it is hard

The table drawing is the easy part. The difficulty is in Python behaviour that is easy to miss:

- **What counts as a number.** `1_000`, `5.` and `1,234` do. `1__0`, `12,34` and `1e400` do not. One odd cell changes how its whole column is aligned.
- **An option that does nothing.** `--int` looks like it formats whole numbers, but it has no effect on text input.
- **Uneven data.** Short rows, blank CSV lines, cells with line breaks and missing headers each have their own rules.
- **33 output formats.** Several escape special characters before measuring the width of a column.

## Why it is fair

- The original program is in the agent's environment, so every behaviour can be checked by running it.
- The instruction lists what is tested and what is not.
- Twelve sample cases show the exact format of inputs and outputs.

## How it is graded

Only the source in `/app/port` is taken from the agent. In a clean container it is built again and run on 1,241 cases. All must match. The cases mix chosen edge cases with random tables, and every expected output comes from the [original program](tests/generate_cases.py).

The program runs in a folder tree that holds only itself and the C++ runtime libraries. There is no Python and no shell to call. The [cheat](../../controls/python-to-cpp-port/solve.sh) is a C++ program that starts the original Python code. It works in the agent's environment and scores 0 here.

## Known limits

- The original project is public, so models may have seen its code. The task tests an exact port, not finding an unknown algorithm.
- One wrong case gives a score of 0. The grader's log records how many cases matched, which helps to explain a failure.
