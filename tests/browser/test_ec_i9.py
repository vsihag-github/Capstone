# GENERATED STUB: replace this whole file when the edge case is implemented
# EC-I9 (group I, built in step 8): The model asks for an extra check that is not on the menu, or beyond the
#   budget
# Required behaviour: A validation error goes back to the model and counts toward the budget; the checklist
#   verdict is unchanged
import pytest

pytestmark = pytest.mark.owed


def test_ec_i9_browser():
    pytest.fail("EC-I9 is not implemented yet (plan step 8)")
