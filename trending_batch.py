"""Batch: three shorts generated from current Google Trends topics."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    for i in range(3):
        print(f"\n===== TRENDING SHORT {i + 1}/3 =====")
        r = subprocess.run([sys.executable, "pipeline.py", "--mode", "trends", "--upload"], cwd=HERE)
        if r.returncode != 0:
            print(f"Short {i + 1} failed (exit {r.returncode}), continuing...")


if __name__ == "__main__":
    main()
