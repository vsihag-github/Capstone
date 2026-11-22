"""Guardrails (T17): untrusted-text handling, PII, refusals, JSON repair, secrets, whitelisting, rate limits, probe sets.

Every module is plain code with no model call. Rules come first; a model-based classifier may be layered on later but
must never be the only line of defence.
"""
