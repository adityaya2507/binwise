"""Test setup: demo mode + a throwaway SQLite database (set before the app is imported)."""

import os
import tempfile

os.environ["DEMO_MODE"] = "true"
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
