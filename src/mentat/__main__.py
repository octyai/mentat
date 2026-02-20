# Allow running as: python -m mentat --data path.parquet --output models

from mentat.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
