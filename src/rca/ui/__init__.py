"""The Streamlit front end (Track B: Streamlit or React; containerised; rate limited; cached).

A thin client: it talks to the two programs over HTTP (`ApiClient`) and never opens their databases, never imports the sealed
truth store and never calls the operator's `markers` route. The knowledge-base page reads the corpus index through the same
retrieval code the agent uses. Run it with `python -m rca.ui` (or `streamlit run src/rca/ui/app.py`).
"""
