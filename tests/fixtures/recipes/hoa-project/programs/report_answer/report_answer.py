"""Has the HOA's answer been written down for this job? Looks for the file the job named and changes nothing."""
import json
import sys
from pathlib import Path


def stop(why):
    print(f"report_answer: {why}", file=sys.stderr)
    sys.exit(1)


place = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["place"]
project = Path(sys.argv[3]).resolve()
report = (project / place).resolve()
if project not in report.parents:
    stop(f"the place {place!r} is outside the project")
if not report.is_file():
    result = {"met": False}
else:
    try:
        said = json.loads(report.read_text(encoding="utf-8"))
    except ValueError:
        stop(f"{place} is not finished or not valid JSON")
    if not isinstance(said, dict) or said.get("answer") not in ("approved", "refused") or not isinstance(said.get("date"), str):
        stop(f'{place} must hold "answer" (approved or refused) and "date"')
    result = {"met": True, "answer": said["answer"], "date": said["date"]}
(Path(sys.argv[2]) / "output.json").write_text(json.dumps(result), encoding="utf-8")
