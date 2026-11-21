import json
from pathlib import Path

from kowr_api.main import app


def export_openapi() -> None:
    destination = Path(__file__).resolve().parents[2] / "frontend" / "openapi.json"
    schema = json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True)
    destination.write_text(f"{schema}\n", encoding="utf-8")


if __name__ == "__main__":
    export_openapi()
