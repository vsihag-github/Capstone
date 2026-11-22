"""`python -m rca.ui`: start the Streamlit front end on 127.0.0.1 (RCA_UI_PORT default 8501; RCA_UI_ADDRESS changes the bind)."""

import os
import sys
from pathlib import Path


def main() -> int:
    try:
        from streamlit.web import cli as streamlit_cli
    except ImportError:
        print("The front end needs Streamlit: pip install -r requirements-ui.txt", file=sys.stderr)
        return 1
    sys.argv = [
        "streamlit",
        "run",
        str(Path(__file__).with_name("app.py")),
        "--server.port",
        os.environ.get("RCA_UI_PORT", "8501"),
        "--server.address",
        os.environ.get("RCA_UI_ADDRESS", "127.0.0.1"),
        "--server.headless",
        "true",
        "--browser.gatherUsageStats",
        "false",
    ]
    return streamlit_cli.main()


if __name__ == "__main__":
    sys.exit(main())
