"""`lrg`, with the wait between pauses cut short so that a drill can see PAUSE. Only the drills start it."""

import os

from lrg.cli import main
from lrg.serve import controller

controller.PAUSE_S = float(os.environ.get("DRILL_PAUSE_S", "2"))
main()
