"""Extraction-improvement experiments E1-E3 (ADR-0060, Proposed): evaluation-only code.

Nothing here is imported by the production `extract` stage, and nothing here changes a request the M7 harness or the
stage sends. It reuses the harness's request builders, reply cache and retry rule through their public names.
"""
