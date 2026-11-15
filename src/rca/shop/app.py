"""The world program: shop services, shopper simulator, admin and operator APIs, storefront, telemetry writer, sealed truth.

Step 0 gives it a home page and /healthz. Later steps add the rest (steps 2 and 3).
"""

from rca.core.web import create_program_app

app = create_program_app(
    "world",
    "The world",
    "The synthetic shop and its shoppers. The shop, the shopper simulator, the admin API and the sealed truth live here.",
)
