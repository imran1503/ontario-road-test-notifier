"""Refresh the browser demo snapshot from the notifier's local source files."""

import ast
import json
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "check_dates.py"
HISTORY = ROOT / "notified_dates.json"
OUTPUT = Path(__file__).with_name("sample-data.js")


def read_config():
    tree = ast.parse(CHECKER.read_text(encoding="utf-8"))
    config = {}
    wanted = {"MY_NAME", "MY_LOCATIONS", "MY_LICENSE_TYPES", "MY_APPOINTMENT"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in wanted:
                    config[target.id] = ast.literal_eval(node.value)
    missing = wanted - config.keys()
    if missing:
        raise ValueError(f"Could not read settings from check_dates.py: {', '.join(sorted(missing))}")
    return config


def parse_booked_date(value):
    for date_format in ("%b %d %Y", "%B %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, date_format).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Unsupported MY_APPOINTMENT format: {value}")


def parse_history():
    appointments = []
    for saved_id in json.loads(HISTORY.read_text(encoding="utf-8")):
        location, test_type, date_text = saved_id.split("|", 2)
        date = datetime.strptime(date_text, "%B %d, %Y").date().isoformat()
        appointments.append({"location": location, "type": test_type, "date": date})
    return appointments


def main():
    config = read_config()
    snapshot = {
        "snapshotDate": datetime.now().date().isoformat(),
        "sourceFile": "notified_dates.json",
        "profile": {
            "name": config["MY_NAME"],
            "locations": config["MY_LOCATIONS"],
            "licenseTypes": config["MY_LICENSE_TYPES"],
            "bookedDate": parse_booked_date(config["MY_APPOINTMENT"]),
        },
        "notifications": parse_history(),
    }
    js = (
        "/* Generated from check_dates.py and notified_dates.json. .env is never read. */\n"
        "export const demoData = "
        + json.dumps(snapshot, ensure_ascii=False, indent=2)
        + ";\n"
    )
    OUTPUT.write_text(js, encoding="utf-8")
    print(f"Updated {OUTPUT.relative_to(ROOT)} with {len(snapshot['notifications'])} saved records.")


if __name__ == "__main__":
    main()
