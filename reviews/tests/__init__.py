"""Pytest test suite for the reviews app.

This package splits the reviews test suite into three modules mirroring
test-cases-reviews.md:

- test_models.py      – Section 1: Model Review (TC_RV_*)
- test_serializers.py  – Section 2: ReviewSerializer (TC_RS_*)
- test_views.py        – Section 3: Views (TC_RVW_*)

Shared fixtures live in conftest.py.
Run: cd agoda-be && pytest reviews/tests/ -v
"""
