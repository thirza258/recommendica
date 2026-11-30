"""Recommendica Desktop: a local-first academic writing and conversion app.

The package has three layers:

* ``engine`` — the canonical document model and the converters around it
  (pure Python, no Qt), usable from tests and the command line;
* ``library``, ``assets``, ``server``, ``compile`` — local storage, the
  loopback server for the editor page, and LaTeX compilation;
* ``ui`` — the PyQt6 shell that hosts the Write editor.
"""

__version__ = "0.1.0"
