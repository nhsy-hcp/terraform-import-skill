import sys

print(
    "Run a submodule: python3 -m tfimport.<module> --help "
    "(discover, mapping, match, gen_imports, cleanup, backend)",
    file=sys.stderr,
)
sys.exit(2)
