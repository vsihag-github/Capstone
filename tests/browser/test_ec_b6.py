# GENERATED STUB: replace this whole file when the edge case is implemented
# EC-B6 (group B, built in step 5): A tool call names a slice, window or version that does not exist
# Required behaviour: A validation error is returned to the model (not a crash); it counts toward the budget
import pytest

pytestmark = pytest.mark.owed


def test_ec_b6_browser():
    pytest.fail("EC-B6 is not implemented yet (plan step 5)")
