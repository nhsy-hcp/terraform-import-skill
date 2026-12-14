import subprocess
from pathlib import Path

import pytest

LIB = Path(__file__).parent.parent / "scripts/lib/e2e.sh"


@pytest.mark.parametrize(
    ("message", "gone"),
    [
        ("An error occurred (404) when calling the HeadBucket operation: Not Found", True),
        ("An error occurred (NoSuchEntity) when calling GetRole: role x cannot be found.", True),
        ("An error occurred (InvalidGroup.NotFound): The security group does not exist", True),
        ("An error occurred (DBSubnetGroupNotFoundFault) when calling Describe", True),
        # run IDs are timestamps, so a name can contain 404
        ("An error occurred (AccessDenied): not allowed on tfimport-e2e-20261214104045-a", False),
        ("An error occurred (403) when calling the HeadBucket operation: Forbidden", False),
        ("Unable to locate credentials", False),
    ],
)
def test_gone_needs_a_not_found_error(message, gone):
    script = 'source "$1"; stub() { echo "$MSG" >&2; return 254; }; gone stub'
    proc = subprocess.run(
        ["bash", "-c", script, "_", str(LIB)], env={"MSG": message, "PATH": "/bin:/usr/bin"}
    )
    assert (proc.returncode == 0) is gone


def test_an_existing_object_is_not_gone():
    assert subprocess.run(["bash", "-c", 'source "$1"; gone true', "_", str(LIB)]).returncode == 1
