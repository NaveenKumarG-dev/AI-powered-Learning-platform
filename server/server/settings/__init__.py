"""Environment-aware Django settings package.

Defaults safely to production settings unless ``DJANGO_ENV`` is explicitly
set to ``development``, ``dev``, ``local``, or ``test``.
"""

import os

_env = os.environ.get('DJANGO_ENV', 'production').strip().lower()

if _env in ('development', 'dev', 'local'):
    from .dev import *  # noqa: F401, F403
elif _env == 'test':
    from .test import *  # noqa: F401, F403
else:
    from .prod import *  # noqa: F401, F403
