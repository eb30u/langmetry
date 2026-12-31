import os, subprocess, sys
from pathlib import Path

home = Path(os.environ["FAN_HOME"]).resolve()
sys.exit(subprocess.call(["java", "-Dfan.home=" + str(home), "-cp", str(home / "lib/java/sys.jar"), "fanx.tools.Fan", "calc.fan", *sys.argv[1:]]))
