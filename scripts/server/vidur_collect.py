"""Hermes' hourly timed job, script only (no AI): read every source into Vidur's database, then label new titles.

Silent on purpose: a timed job's printed output is sent to Aman, and an hourly message would be noise.
A part that fails is logged in the database, and the morning brief says so.
"""
import io
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import cli  # noqa: E402

cli.main(["collect"], io.StringIO())
cli.main(["label"], io.StringIO())
