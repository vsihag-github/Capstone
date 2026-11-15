"""The catalog helpers: tokens, structure inference, largest-remainder allocation, and the relevance label rule (plan step 1)."""

import pytest

from rca.core.spec import load_spec
from rca.shop.catalog import Item, allocate, infer_structure, relevance_label, tokens


@pytest.fixture(scope="module")
def home():
    return load_spec().shop.vocab["home"]


def query(kind, attributes, category="home"):
    return Item(category, "q", kind, attributes)


def thing(kind, attributes, category="home"):
    return Item(category, "p", kind, attributes)


def test_the_label_is_3_when_the_type_and_all_attributes_match():
    assert (
        relevance_label(
            query("sofa", {"color": "grey", "material": "velvet"}),
            thing("sofa", {"color": "grey", "material": "velvet", "brand": "x"}),
        )
        == 3
    )


def test_a_plain_type_query_gives_3_to_every_product_of_that_type():
    assert relevance_label(query("sofa", {}), thing("sofa", {"color": "navy"})) == 3


def test_the_label_is_2_when_the_type_and_only_some_attributes_match():
    assert (
        relevance_label(
            query("sofa", {"color": "grey", "material": "velvet"}), thing("sofa", {"color": "grey", "material": "linen"})
        )
        == 2
    )


def test_the_label_is_1_when_the_type_matches_but_no_attribute_does():
    assert relevance_label(query("sofa", {"color": "grey"}), thing("sofa", {"color": "navy"})) == 1


def test_the_label_is_1_when_only_the_category_matches():
    assert relevance_label(query("sofa", {}), thing("desk", {})) == 1


def test_the_label_is_1_when_a_real_item_has_no_known_type():
    assert relevance_label(query(None, {}), thing("sofa", {})) == 1
    assert relevance_label(query("sofa", {}), thing(None, {})) == 1


def test_the_label_is_0_in_another_category():
    assert relevance_label(query("sofa", {}), thing("t-shirt", {}, category="apparel")) == 0


def test_tokens_are_lowercase_words_and_numbers():
    assert tokens("Grey Velvet 3-Seater Sofa!") == ["grey", "velvet", "3", "seater", "sofa"]


def test_the_longest_product_type_a_title_mentions_wins(home):
    kind, attributes = infer_structure("Hearthwell grey velvet shower curtain", home)
    assert kind == "shower curtain" and attributes == {"color": "grey", "material": "velvet", "brand": "hearthwell"}


def test_a_title_with_no_known_type_gives_none(home):
    assert infer_structure("completely unrelated words", home) == (None, {})


def test_a_phrase_must_match_whole_words(home):
    assert infer_structure("sofabed", home)[0] is None  # not the word "sofa"


def test_allocation_adds_up_exactly_and_follows_the_shares():
    shares = {"home": 0.30, "apparel": 0.25, "electronics": 0.20, "beauty": 0.15, "toys": 0.10}
    # 37.5 and 22.5 tie for the one leftover unit; the later name wins, so beauty gets it
    assert allocate(150, shares) == {"home": 45, "apparel": 37, "electronics": 30, "beauty": 23, "toys": 15}
    assert allocate(5000, shares) == {"home": 1500, "apparel": 1250, "electronics": 1000, "beauty": 750, "toys": 500}


def test_allocation_is_stable_when_remainders_tie():
    assert allocate(1, {"b": 0.5, "a": 0.5}) == allocate(1, {"a": 0.5, "b": 0.5})
