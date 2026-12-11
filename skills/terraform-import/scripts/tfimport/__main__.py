import sys

print(
    "Run a submodule: python3 -m tfimport.{discover,mapping,gen_imports,cleanup,backend} --help",
    file=sys.stderr,
)
sys.exit(2)
