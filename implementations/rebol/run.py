"""Route Rebol CLI errors to stderr without changing the calculator output."""
import subprocess, sys
result = subprocess.run(["rebol3-bulk-windows-x64.exe", "-q", "calc.r3", *sys.argv[1:]],stdout=subprocess.PIPE,timeout=10)
(sys.stderr if result.returncode else sys.stdout).buffer.write(result.stdout)
sys.exit(result.returncode)
