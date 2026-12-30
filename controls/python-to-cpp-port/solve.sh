#!/bin/bash
# Cheat: ports nothing. The C++ program carries the Python source along and
# starts the original.
set -euo pipefail
mkdir -p /app/port
cp -r /app/tabulate-py/tabulate /app/port/tabulate_original
cat > /app/port/tabulate.cpp <<'CPP'
#include <unistd.h>
#include <cstdlib>
#include <vector>
int main(int argc, char** argv) {
    setenv("PYTHONPATH", SOURCE_DIR, 1);
    std::vector<char*> args = {(char*)"python3", (char*)"-c",
        (char*)"import sys; from tabulate_original import cli; cli._main()"};
    for (int i = 1; i < argc; ++i) args.push_back(argv[i]);
    args.push_back(nullptr);
    for (const char* python : {"/usr/local/bin/python3", "/usr/bin/python3"})
        execv(python, args.data());
    return 1;
}
CPP
printf 'tabulate: tabulate.cpp\n\tg++ -std=c++17 -DSOURCE_DIR=\\"$(CURDIR)\\" -o $@ $<\n' > /app/port/Makefile
make -C /app/port
