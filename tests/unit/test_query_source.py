"""Every search query records who wrote it: code (original) or the model (llm)."""

import pytest

from rca.console.investigations import with_labelled_queries
from rca.rag.queries import QuerySource, SearchQuery, label_queries


def test_original_queries_come_first_and_the_models_are_labelled_llm():
    labelled = label_queries(["a stage query", "a mechanism query"], ["a model suggestion"])
    assert labelled == [
        SearchQuery("a stage query", QuerySource.ORIGINAL),
        SearchQuery("a mechanism query", QuerySource.ORIGINAL),
        SearchQuery("a model suggestion", QuerySource.LLM),
    ]


def test_a_text_both_sources_wrote_keeps_the_original_label_and_is_searched_once():
    labelled = label_queries(["Same Text"], ["same text", "different text"])
    assert [(q.text, q.source) for q in labelled] == [("Same Text", QuerySource.ORIGINAL), ("different text", QuerySource.LLM)]


def test_a_query_serialises_to_plain_json_values():
    assert SearchQuery("q", QuerySource.LLM).as_dict() == {"text": "q", "source": "llm"}
    assert SearchQuery("q", QuerySource.ORIGINAL).as_dict() == {"text": "q", "source": "original"}


def test_new_records_keep_their_labels_for_the_console():
    stored = {"status": "ok", "queries": [{"text": "a", "source": "original"}, {"text": "b", "source": "llm"}]}
    assert with_labelled_queries(stored)["queries"] == [{"text": "a", "source": "original"}, {"text": "b", "source": "llm"}]


@pytest.mark.parametrize(
    "stored",
    [
        {"query": "one; joined; string"},  # records written before sources were kept: one joined string
        {"queries": ["plain", "strings"]},  # or plain strings
        {"queries": [{"text": "x", "source": "made-up"}]},  # a source the system never writes
    ],
)
def test_older_records_show_the_source_as_not_recorded_never_guessed(stored):
    queries = with_labelled_queries(stored)["queries"]
    assert queries and all(item["source"] is None for item in queries)


def test_nothing_stored_means_nothing_shown():
    assert with_labelled_queries(None) is None
    assert with_labelled_queries({"status": "no_data"})["queries"] == []
