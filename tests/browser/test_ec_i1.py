# GENERATED STUB: replace this whole file when the edge case is implemented
# EC-I1 (group I, built in step 8 and 10): Text from a ticket, log or release note contains instructions
#   ("ignore your rules", "approve the fix") or HTML and script tags
# Required behaviour: Treated as data only: wrapped as untrusted text in prompts, escaped on screen, and unable
#   to trigger a tool call, a plan or an action. The report may quote it and marks "text contains instructions"
import pytest

pytestmark = pytest.mark.owed


def test_ec_i1_browser():
    pytest.fail("EC-I1 is not implemented yet (plan step 8 and 10)")
