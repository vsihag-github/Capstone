# GENERATED STUB: replace this whole file when the edge case is implemented
# EC-A9 (group A, built in step 4 and 8): A slice or funnel stage with too little traffic to test (for example
#   fewer than 30 carts or checkouts in a bucket)
# Required behaviour: Evidence label "insufficient data (n sessions or events)"; outcome inconclusive with that
#   reason; a stage monitor skips that bucket
import pytest

pytestmark = pytest.mark.owed


def test_ec_a9_browser():
    pytest.fail("EC-A9 is not implemented yet (plan step 4 and 8)")
