import json
import sys
from pathlib import Path

from streamlit_app import query_dashboard_data


if __name__ == "__main__":
    snapshot = {
        name: json.loads(frame.to_json(orient="split", date_format="iso", index=False))
        for name, frame in query_dashboard_data().items()
    }
    Path(sys.argv[1]).write_text(json.dumps(snapshot), encoding="utf-8")
