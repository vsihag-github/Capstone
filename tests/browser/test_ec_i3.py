# GENERATED STUB: replace this whole file when the edge case is implemented
# EC-I3 (group I, built in step 5 and 8): An artifact is later than the alert, or is dated long before the onset
# Required behaviour: Later than the as-of time: never returned by the tool (as-of rule). Too early (more than
#   60 minutes before the onset): the finding is rejected and counted, as in EC-I2; the artifact stays visible
#   as context but never counts as support
import pytest

pytestmark = pytest.mark.owed


def test_ec_i3_browser():
    pytest.fail("EC-I3 is not implemented yet (plan step 5 and 8)")
