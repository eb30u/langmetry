import subprocess, sys

r = subprocess.run(["eui", "-batch", "calc.ex", *sys.argv[1:]], stdout=subprocess.PIPE)
(sys.stderr if r.returncode else sys.stdout).buffer.write(r.stdout)
sys.exit(r.returncode)
