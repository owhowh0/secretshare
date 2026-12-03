"""Run SecretShare's quick local checks."""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check_api() -> int:
    print("Quick API checks. Run live OAuth and TLS separately.", flush=True)
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-rs",
            "--strict-markers",
            "-m",
            "not integration",
            "--ignore=tests/test_tls.py",
        ],
        cwd=ROOT / "api",
    ).returncode


def check_web() -> int:
    bun = shutil.which("bun")
    if not bun or not shutil.which("node"):
        print(
            "Web checks require Bun and Node.js on PATH. See README.md#web-tests.",
            file=sys.stderr,
        )
        return 1

    commands = (
        ("x", "--no-install", "next", "typegen"),
        ("x", "--no-install", "tsc", "--noEmit"),
        ("run", "test:unit"),
    )
    for args in commands:
        print(f"> bun {' '.join(args)}", flush=True)
        result = subprocess.run([bun, *args], cwd=ROOT / "web")
        if result.returncode:
            return result.returncode
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("area", choices=("api", "web"))
    args = parser.parse_args()
    return check_api() if args.area == "api" else check_web()


if __name__ == "__main__":
    sys.exit(main())
