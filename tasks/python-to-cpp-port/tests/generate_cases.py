"""Build cases.json by running the original Python program.

Usage: python generate_cases.py PATH_TO_PYTHON_TABULATE [SEED] [RANDOM_COUNT]

The expected output of every case comes from the original, never by hand.
wcwidth must not be installed, because it changes how width is measured.
"""
import io
import json
import os
import random
import sys

FORMATS = '''asciidoc colon_grid double_grid double_outline fancy_grid
fancy_outline github grid heavy_grid heavy_outline html jira latex
latex_booktabs latex_longtable latex_raw mixed_grid mixed_outline orgtbl
outline pipe plain presto pretty psql rounded_grid rounded_outline rst simple
simple_grid simple_outline tsv unsafehtml'''.split()

PEOPLE = 'name age score\nAlice 24 19.5\nBob 5 7.25\nCarol 101 1e3\n'
MIXED = ('item,count,price,ok\nbolt,"1,200",0.5,True\nnut,7,12.25,False\n'
         'a|b,,3,True\n<b>&"q",-3,1e-7,\n')
LINES = ('id,note,n\n1,"first line\nsecond, longer line",10\n2,short,2.5\n'
         '3,"a\n\nb",\n')

NUMBERS = ['0', '7', '-3', '+5', '007', '1_000', '1__0', '_1', '12345678901234567890',
           '1.5', '-0.25', '.5', '5.', '-.5', '+.5', '1e3', '1E-7', '2.5e+10', '1_0.2_5',
           '1e400', '-1e400', '1e-400', '-0', '-0.0', '0.1', '100000', '1000000',
           '1234567.891', '123456789', '0.000012345', '99999.95', '2.675', '1e16', '1e22',
           '1,234', '1,234,567', '1,234.5', '-9,876.50', '12,34', '1,23', '1234,567', ',123',
           '1,234,', '1,234.', '+1,000', 'nan', 'NaN', '-nan', '+nan', 'inf', '-inf', '+inf',
           'INF', 'Infinity', '-Infinity', '0x10', '1e', 'e5', '1.2.3', '--1', '1-1', '.', '+',
           '-', '1.0e', '3.', '1e5.5']
WORDS = ['a', 'bolt', 'True', 'False', 'true', 'None', 'x_y', 'a|b', '||', '<b>', 'R&D', '50%',
         '$5', '#1', '~', '^', '{x}', 'back\\slash', '"', "it's", '*', '-', '--', 'naïve', 'żółć',
         'дом', '日本語', '→', '😀', 'e\u0301', 'longer-word-here', '=', '+', ':', '..', '&amp;']
FLOATS = ['g', '.3g', '.10g', '.0g', 'f', '.0f', '.2f', '.1f', 'e', '.3e', '.0e', '%', '.1%',
          ',.2f', ',f', ',g', '+g', '+.2f', '+,.1f', '.15g', ',.0%', '+.2e']
ALIGNS = ['left', 'right', 'center', 'decimal', 'global']


def load_original(path):
    sys.path.insert(0, path)
    import tabulate
    from tabulate import cli
    assert tabulate.wcwidth is None, 'uninstall wcwidth first'

    def run(args, stdin):
        saved = sys.argv, sys.stdin, sys.stdout
        sys.argv = ['tabulate'] + args
        sys.stdin = io.StringIO(stdin)
        sys.stdout = io.StringIO()
        try:
            cli._main()
            return sys.stdout.getvalue()
        finally:
            sys.argv, sys.stdin, sys.stdout = saved
    return run


def chosen_cases():
    for fmt in FORMATS:
        yield ['-1', '-f', fmt], PEOPLE
        yield ['-f', fmt], PEOPLE
        yield ['-r', 'csv', '-1', '-f', fmt], MIXED
        yield ['-r', 'csv', '-1', '-f', fmt], LINES
        yield ['-r', 'csv', '-f', fmt, '-H', 'x,y'], LINES
        yield ['-r', 'csv', '-f', fmt, '--colalign', 'right center left'], MIXED
        yield ['-f', fmt], ''
        yield ['-1', '-f', fmt], 'only headers here\n'
        yield ['-r', 'csv', '-1', '-f', fmt], 'h1,h2\n,\n,x\n'
    # Reading separated text.
    yield [], '  leading spaces\n\n   \nlast line'
    yield ['-s', ','], 'a, 12 ,b\n c,3.5 , 7 \n'
    yield ['-s', ';', '-1'], 'a;b\n1;2;3\n4\n'
    yield ['-s', '\\t'], 'a b\tc\n1\t\t2\n'
    yield ['-s', '\\|'], 'a|b\n1|2\n'
    yield ['--sep=::'], 'a::b\n1:2::3\n'
    # Reading CSV.
    for text in ('a,"b ""q"" c",d\n', '"open\nquote', 'a"b,c"\n"x"y,z\n', '\n\na,b\n\n1\n',
                 '""\n', ',\n', 'a,b', '"1,234",x\n"1,234.50",y\n', '"1\n",2\n3,4\n',
                 '" 1",a\n"2 ",b\n', '"a\n",b\n"\nc",d\n', '\n\n'):
        yield ['-r', 'csv'], text
        yield ['-r', 'csv', '-1', '-f', 'grid'], text
        yield ['-r', 'csv', '-H', 'keys', '-f', 'pipe'], text
    # Header options.
    for value in ('firstrow', 'keys', 'a', 'a,b,c,d,e', '', 'a,,c', 'héé,x|y'):
        for fmt in ('simple', 'github', 'latex', 'rst'):
            yield ['-H', value, '-f', fmt], PEOPLE
            yield ['--headers', value, '-f', fmt], ''
    # Every number format against every kind of number, alone in a column.
    good = ['1.5', '-0.25', '1e3', '1,234.5', '-9,876.50', '1234567.891', '0.000012345',
            '99999.95', '2.675', '1e22', '-0.0', 'nan', 'inf', '-inf', '7', '1,234', '1_0.2_5', '']
    for spec in FLOATS:
        yield ['-F', spec], '\n'.join('x ' + g for g in good) + '\n'
        yield ['--float=' + spec, '-s', ' ', '-I', ',', '-f', 'psql'], '\n'.join(
            '%s %s' % (g, i) for i, g in enumerate(good)) + '\n'
    # Every awkward value next to a plain integer, then next to a plain float.
    for value in NUMBERS + WORDS:
        yield ['-s', ' '], '%s 1\n22 2\n' % value
        yield ['-s', ' ', '-f', 'psql', '-F', '.2f'], '%s 1\n2.5 2\n' % value


def random_cases(rng, count):
    def cell(kind):
        roll = rng.random()
        if roll < 0.08:
            return ''
        if roll < 0.12:
            return rng.choice(NUMBERS + WORDS)
        if kind == 'int':
            return rng.choice([str(rng.randint(-9999, 99999)), format(rng.randint(0, 10**7), ',')])
        if kind == 'float':
            return rng.choice(['%.*f' % (rng.randint(0, 5), rng.uniform(-1000, 1000)),
                               '%.*e' % (rng.randint(0, 4), rng.uniform(-10, 10) *
                                         10 ** rng.randint(-20, 20)),
                               format(rng.uniform(0, 10**7), ',.2f')])
        if kind == 'bool':
            return rng.choice(['True', 'False'])
        if kind == 'number':
            return rng.choice(NUMBERS)
        return rng.choice(WORDS)

    for _ in range(count):
        kinds = [rng.choice(['int', 'float', 'bool', 'number', 'word', 'word'])
                 for _ in range(rng.randint(1, 5))]
        rows = [[cell(k) for k in kinds] for _ in range(rng.randint(1, 6))]
        for row in rows:
            if rng.random() < 0.12:
                del row[rng.randint(1, len(row)):]
            elif rng.random() < 0.06:
                row.append(cell('word'))
        args = ['-f', rng.choice(FORMATS)]
        if rng.random() < 0.6:
            for row in rows:
                for i, value in enumerate(row):
                    if rng.random() < 0.10:
                        row[i] = value + '\n' + cell('word')
                    elif rng.random() < 0.06:
                        row[i] = ' ' + value + '  '
            text = '\n'.join(','.join(
                '"%s"' % v.replace('"', '""') if set(v) & set(',"\n') or rng.random() < 0.1 else v
                for v in row) for row in rows)
            args += ['-r', 'csv']
        else:
            sep = rng.choice([None, ';', ' ', '\t'])
            text = '\n'.join((sep or '  ').join(row) for row in rows)
            if sep:
                args += ['-s', '\\t' if sep == '\t' else sep]
        text += rng.choice(['\n', '\n', ''])
        roll = rng.random()
        if roll < 0.5:
            args += ['-1']
        elif roll < 0.6:
            args += ['-H', 'keys']
        elif roll < 0.75:
            args += ['-H', ','.join(rng.choice(WORDS[:12]) for _ in range(rng.randint(1, 6)))]
        if rng.random() < 0.4:
            args += ['-F', rng.choice(FLOATS)]
        if rng.random() < 0.15:
            args += ['-I', rng.choice([',', '05d', 'x'])]
        if rng.random() < 0.3:
            args += ['--colalign', ' '.join(rng.choice(ALIGNS) for _ in range(rng.randint(1, 5)))]
        yield args, text


def build(original, seed, count):
    run = load_original(original)
    cases, seen = [], set()
    everything = list(chosen_cases()) + list(random_cases(random.Random(seed), count))
    for args, stdin in everything:
        key = json.dumps([args, stdin])
        if key in seen:
            continue
        seen.add(key)
        cases.append(dict(args=args, stdin=stdin, stdout=run(args, stdin)))
    return cases


if __name__ == '__main__':
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 20261230
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 600
    cases = build(sys.argv[1], seed, count)
    target = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cases.json')
    with open(target, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(cases, fh, ensure_ascii=True, indent=0)
        fh.write('\n')
    print('%d cases written to %s' % (len(cases), target))
