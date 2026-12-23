"""Check an airdrop proof yourself:  python verify.py proof.json PUBLISHED_ROOT"""
import json, sys
from tree import check

proof = json.load(open(sys.argv[1]))
if check(proof, sys.argv[2]):
    print("VALID:", proof["wallet"], "is", "ON" if proof["listed"] else "NOT on", "the list")
else:
    print("INVALID proof")
    sys.exit(1)
