# GENERATED STUB: replace this whole file when the edge case is implemented
# EC-I10 (group I, built in step 8): A stage rate moves the other way (rises) while another falls, or two causes
#   share one stage
# Required behaviour: Rises are shown as offsets, not hidden; one stage may show more than 100% with a note; for
#   two causes in one stage the report says "split not determined"
import pytest

pytestmark = pytest.mark.owed


def test_ec_i10_browser():
    pytest.fail("EC-I10 is not implemented yet (plan step 8)")
