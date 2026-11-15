# GENERATED STUB: replace this whole file when the edge case is implemented
# EC-C7 (group C, built in step 8): Prompt would exceed about 6,000 tokens
# Required behaviour: Trimmed by priority (lowest-ranked retrieved text first, then evidence summaries); never
#   over the limit; a badge says "evidence shortened"
import pytest

pytestmark = pytest.mark.owed


def test_ec_c7_browser():
    pytest.fail("EC-C7 is not implemented yet (plan step 8)")
