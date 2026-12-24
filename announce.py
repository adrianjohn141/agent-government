"""Post to the town notice board. Usage: python3.12 announce.py "A storm is coming." """
import sys

from town.record import Record


def main(args: list) -> int:
    record = Record()
    try:
        record.post_notice(" ".join(args))
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        record.close()
    print("Posted. The town reads it at the next turn.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
