"""HTTP client for the world (shop) and the investigator. Every failure becomes `Unavailable` with a safe message to show."""

import httpx

DEFAULT_INVESTIGATOR_URL = "http://127.0.0.1:8200"
DEFAULT_WORLD_URL = "http://127.0.0.1:8100"


class Unavailable(Exception):
    """A program did not answer or refused. The text is fixed and never contains a key, a header or a stack trace."""


class ApiClient:
    def __init__(
        self,
        investigator_url: str = DEFAULT_INVESTIGATOR_URL,
        world_url: str = DEFAULT_WORLD_URL,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 5.0,
    ):
        self.investigator_url, self.world_url = investigator_url.rstrip("/"), world_url.rstrip("/")
        self._http = httpx.Client(transport=transport, timeout=timeout)

    def _request(self, method: str, base: str, path: str, program: str, **kwargs):
        try:
            response = self._http.request(method, base + path, **kwargs)
        except httpx.HTTPError:
            raise Unavailable(f"The {program} is not reachable at {base}. Is `rca start` running?") from None
        if response.status_code == 404:
            raise Unavailable(f"{path}: not found")
        if response.status_code == 409:
            raise Unavailable(_reason(response, "the shop refused: an incident may already be active (reset it first)"))
        if response.status_code >= 400:
            raise Unavailable(f"{path}: the {program} answered HTTP {response.status_code}")
        try:
            return response.json()
        except ValueError:
            raise Unavailable(f"{path}: the {program} sent something that is not JSON") from None

    def health(self) -> dict[str, bool]:
        """Is each program up? Never raises."""
        status = {}
        for name, base in (("investigator", self.investigator_url), ("world", self.world_url)):
            try:
                status[name] = self._http.get(base + "/healthz").status_code == 200
            except httpx.HTTPError:
                status[name] = False
        return status

    # ---- the investigator ------------------------------------------------------------------------------------------------
    def monitors(self) -> dict:
        return self._request("GET", self.investigator_url, "/api/monitors", "investigator")

    def incidents(self) -> list[dict]:
        return self._request("GET", self.investigator_url, "/api/incidents", "investigator")

    def investigations(self) -> list[dict]:
        return self._request("GET", self.investigator_url, "/api/investigations", "investigator")["investigations"]

    def investigation(self, investigation_id: str) -> dict:
        return self._request("GET", self.investigator_url, f"/api/investigations/{investigation_id}", "investigator")

    # ---- the shop's demo controls (a presenter action on the demo shop only; never the truth markers) -------------------------
    def demo_incidents(self) -> list[dict]:
        return self._request("GET", self.world_url, "/operator/incidents", "shop")

    def preview(self, label: str) -> dict:
        return self._request("GET", self.world_url, f"/operator/preview/{label}", "shop")

    def inject(self, label: str) -> dict:
        return self._request("POST", self.world_url, "/operator/inject", "shop", json={"incident": label})

    def reset(self) -> dict:
        return self._request("POST", self.world_url, "/operator/reset", "shop")


def _reason(response: httpx.Response, default: str) -> str:
    try:
        detail = response.json().get("detail", {})
        return str(detail.get("error", default)) if isinstance(detail, dict) else default
    except (ValueError, AttributeError):
        return default
