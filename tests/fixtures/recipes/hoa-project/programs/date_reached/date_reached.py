"""Has the agreed date been reached? Compares it with today and changes nothing."""
import json
import sys
from datetime import date
from pathlib import Path

given = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["date"]
try:
    day = date.fromisoformat(given)
except ValueError:
    print(f"date_reached: {given!r} is not a date (YYYY-MM-DD)", file=sys.stderr)
    sys.exit(1)
result = {"met": True, "date": given} if date.today() >= day else {"met": False}
(Path(sys.argv[2]) / "output.json").write_text(json.dumps(result), encoding="utf-8")
