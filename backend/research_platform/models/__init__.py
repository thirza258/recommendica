"""Model exports for the research platform.

Importing the modules here is what registers every model with Django.  Domain
modules may reference each other by string label, so import order does not
matter.
"""

from .accounts import *  # noqa: F401,F403
from .academy import *  # noqa: F401,F403
from .collaboration import *  # noqa: F401,F403
from .core import *  # noqa: F401,F403
from .discovery import *  # noqa: F401,F403
from .intelligence import *  # noqa: F401,F403
from .labs import *  # noqa: F401,F403
from .projects import *  # noqa: F401,F403
from .publishing import *  # noqa: F401,F403
from .reviews import *  # noqa: F401,F403
from .scholarly import *  # noqa: F401,F403