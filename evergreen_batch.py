"""Batch: evergreen curiosity shorts (the proven 'everyday why/how' lane)."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

TOPICS = [
    "Why is the sky blue",
    "Why do we dream",
    "Why does your stomach growl when you're hungry",
    "How do noise-cancelling headphones actually work",
]


def main():
    for i, topic in enumerate(TOPICS, 1):
        print(f"\n===== EVERGREEN SHORT {i} OF {len(TOPICS)}: {topic} =====")
        result = subprocess.run(
            [sys.executable, "pipeline.py", "--topic", topic, "--upload"],
            cwd=HERE,
        )
        if result.returncode != 0:
            print(f"Short {i} failed (exit {result.returncode}), continuing...")


if __name__ == "__main__":
    main()
