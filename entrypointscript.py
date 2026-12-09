"""
   Copyright (C) 2017- enen92
   This file is part of screensaver.atv4 - https://github.com/enen92/screensaver.atv4

   SPDX-License-Identifier: GPL-2.0-only
   See LICENSE for more information.
"""

import sys

from resources.lib import atv

if len(sys.argv) > 1 and sys.argv[1] in ("setup-certificate", "remove-certificate"):
    from resources.lib.apple_tls import configure
    configure(remove=sys.argv[1] == "remove-certificate")
else:
    atv.run(len(sys.argv) > 1)
