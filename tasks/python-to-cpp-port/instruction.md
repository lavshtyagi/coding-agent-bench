# Port the tabulate command line to C++

`/app/tabulate-py` holds **python-tabulate**, a Python program that prints tables. Write a C++ version of its command line in `/app/port`.

For the inputs described below, your program must print **exactly** the same bytes as the original.

## What to deliver

- Put your source code and a `Makefile` in `/app/port`.
- Running `make` in that folder must build a program at `/app/port/tabulate`.
- Use C++17 and the standard library only. The compiler is `g++`.
- The program must do the work itself. It must not start another program or need any other file. It is tested in an empty directory tree with no Python and no shell.

## What it must support

It reads the table from standard input and writes the result to standard output. These options work as they do in the original:

| Option | Values that are tested |
|---|---|
| `-f`, `--format` | Every format the original lists, except `mediawiki`, `moinmoin` and `textile` |
| `-1`, `--header` | |
| `-H`, `--headers` | `firstrow`, `keys`, or a list such as `a,b,c` |
| `-r`, `--read` | `rsv` and `csv` |
| `-s`, `--sep` | Plain text such as `,` or `::`, and the escapes `\t` and `\|` |
| `-F`, `--float` | `[+][,][.N]` followed by `e`, `f`, `g` or `%` |
| `-I`, `--int` | Any text |
| `--colalign` | A list of `left`, `right`, `center`, `decimal`, `global` |

Long options are written in full, as `--name value` or `--name=value`.

## Inputs

- Input is UTF-8. It can hold any printable characters, including quotes, accents, Chinese or Japanese text and emoji. The original runs without the optional `wcwidth` package, so every code point counts as one column.
- Lines end with `\n`. CSV cells can hold line breaks inside quotes. The last line may have no line ending.
- Rows can have different lengths, and the input can be empty.

These are **not** tested: `jsonl` input, file names as arguments, `-o`, `-h`, invalid options, control characters other than tab and newline, terminal colour codes, digits outside `0`-`9`, and spaces other than the ordinary space.

## Help

- `/app/examples` has 12 sample cases. Each has `args.json`, `stdin.txt` and `stdout.txt`.
- The original works in this environment, so you can compare the two: `cd /app/tabulate-py && python -m tabulate -1 -f grid < file.txt`.
- The hidden tests compare more than 1,000 cases. All of them must match.
