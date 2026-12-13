"""Command line: generate | run | demo | reset | test"""
import argparse
import shutil
import sys
from pathlib import Path

from . import bronze, generator
from .config import Settings

MAX_DAYS = 70  # keeps generated dates in the past


def reset(settings) -> None:
    for path in Path(settings.landing).glob("*"):
        if bronze.FILE_PATTERN.match(path.name):
            path.unlink()
    lake = Path(settings.lake)
    for layer in ("bronze", "silver", "gold", "quarantine", "meta"):
        shutil.rmtree(lake / layer, ignore_errors=True)
    print("Removed generated files and the local lakehouse.")


def execute(settings) -> int:
    from . import pipeline
    from .spark import local_session

    spark = local_session()
    try:
        report = pipeline.run(spark, settings)
    finally:
        spark.stop()
    print(f"\nResult: {report['status'].upper()}")
    for problem in report["problems"]:
        print(f"  - {problem}")
    for event in report["drift"]:
        print(f"  drift in {event['file']}: missing {event['missing']}, new {event['unknown']}, "
              f"suggestions {event['suggestions']}")
    for entity, s in report["quality"].items():
        print(f"  {entity:10} received={s['received']} valid={s['valid']} rejected={s['rejected']}")
    return 0 if report["status"] == "published" else 2


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="driftguard")
    commands = parser.add_subparsers(dest="command", required=True)
    gen = commands.add_parser("generate", help="create fake source files")
    gen.add_argument("--day", type=int, required=True, help=f"day number, 1-{MAX_DAYS}")
    gen.add_argument("--drift", action="store_true", help="rename a column in the orders file")
    demo = commands.add_parser("demo", help="reset, generate several days and run")
    demo.add_argument("--days", type=int, default=30)
    commands.add_parser("run", help="run the pipeline on whatever is in data/landing")
    commands.add_parser("reset", help="delete generated data and tables")
    commands.add_parser("test", help="run the test suite")
    args = parser.parse_args(argv)
    settings = Settings.from_env()

    if args.command == "test":
        import pytest

        return pytest.main(["-q", "-p", "no:cacheprovider", "tests"])
    if args.command in ("generate", "demo"):
        count = args.day if args.command == "generate" else args.days
        if not 1 <= count <= MAX_DAYS:
            parser.error(f"day must be between 1 and {MAX_DAYS}")
    if args.command == "generate":
        generator.write_day(settings.landing, args.day, args.drift)
        print(f"Wrote day {args.day} files to {settings.landing}")
        return 0
    if args.command == "reset":
        reset(settings)
        return 0
    if args.command == "demo":
        reset(settings)
        for day in range(1, args.days + 1):
            generator.write_day(settings.landing, day)
    return execute(settings)


if __name__ == "__main__":
    sys.exit(main())
