"""Shared test setup.

Tests must give the same result on every machine, so they ignore the user's private
brain/config.local.json (capital, risk %, watchlist). Set in os.environ so that
subprocess-based CLI tests inherit it too.
"""
import os

os.environ["TRADEBRAIN_IGNORE_LOCAL"] = "1"
