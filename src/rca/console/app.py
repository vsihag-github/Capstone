"""The investigator program: detector, agent, tools, retrieval, model gateway and the web console.

Step 0 gives it a home page, /healthz, and the "no AI explanation available" banner (decision D9 P1). Later steps add the rest.
"""

from rca.core.config import get_settings
from rca.core.web import create_program_app


def _no_model_banner() -> str | None:
    settings = get_settings()
    if settings.llm_configured:
        return None
    missing = " and ".join(settings.missing_llm_variables())
    return f"No AI explanation available: {missing} not set. Evidence labels are still shown."


app = create_program_app(
    "investigator",
    "The investigator",
    "Watches the shop, finds drops in search-to-order conversion, and explains them with cited evidence.",
    banner=_no_model_banner,
)
