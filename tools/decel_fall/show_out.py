import sys
sys.stdout.reconfigure(encoding="utf-8")
print(open(sys.argv[1], encoding="utf-8", errors="replace").read())
