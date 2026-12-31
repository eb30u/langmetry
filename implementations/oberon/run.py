"""Run the compiled Oberon calculator, supplying the OBNC DLL directory on PATH."""
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
obnc = os.path.abspath(os.path.join(here, "..", "..", ".tools", "v35", "obnc", "obnc-0.17.2"))
os.environ["PATH"] = obnc + os.pathsep + os.path.join(obnc, "bin") + os.pathsep + os.environ.get("PATH", "")
exe = os.path.join(here, "calc.exe")
result = subprocess.run([exe, *sys.argv[1:]])
sys.exit(result.returncode)
