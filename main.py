import os
import sys

# В оконной программе Windows нет консоли: даём библиотекам "пустой" вывод, чтобы они не падали.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

from officestudio.gui import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv))
