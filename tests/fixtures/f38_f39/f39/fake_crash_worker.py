import sys
print("crash", file=sys.stderr)
raise SystemExit(3)
