# GENERATED STUB: replace this whole file when the edge case is implemented
# EC-B1 (group B, built in step 5): A tool times out or errors
# Required behaviour: One retry, then that item is "unavailable" with the reason; the checklist continues
import pytest

pytestmark = pytest.mark.owed


def test_ec_b1_browser():
    pytest.fail("EC-B1 is not implemented yet (plan step 5)")
