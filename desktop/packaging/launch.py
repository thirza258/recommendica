"""Entry point of frozen builds (see recommendica.spec).

From source, run ``python -m recommendica_desktop`` instead.
"""

import sys

from recommendica_desktop.app import main

sys.exit(main())
