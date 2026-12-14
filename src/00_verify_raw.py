"""Phase 0: confirm all six raw files exist and match the expected row counts.

Run: .venv\\Scripts\\python src\\00_verify_raw.py
"""
import sys
from utils import RAW, EXPECTED_ROWS, count_csv_rows

ok = True
print(f"{'file':<28}{'expected':>14}{'actual':>14}  status")
for name, expected in EXPECTED_ROWS.items():
    path = RAW / name
    if not path.exists():
        print(f"{name:<28}{expected:>14,}{'MISSING':>14}  FAIL")
        ok = False
        continue
    actual = count_csv_rows(path)
    status = "OK" if actual == expected else "MISMATCH"
    ok &= actual == expected
    print(f"{name:<28}{expected:>14,}{actual:>14,}  {status}")

print("\nAll counts match." if ok else "\nOne or more files FAILED verification.")
sys.exit(0 if ok else 1)
