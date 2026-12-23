"""Sorted Merkle tree over wallet addresses, inspired by the sorted tree in the Zoodles notes.

Each leaf hashes a pair of neighbours in the sorted list, so one kind of proof shows either
"this wallet is in the list" or "this wallet is not". BLAKE3 throughout.
"""
from blake3 import blake3

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
LOW, HIGH = b"\x00" * 33, b"\xff" * 33  # sentinels, below and above every real key


def key(wallet):
    """Solana address -> 33-byte sort key. Raises ValueError if it is not 32 bytes of base58."""
    if not 32 <= len(wallet) <= 44:
        raise ValueError("not a Solana address")
    n = 0
    for c in wallet:
        n = n * 58 + B58.index(c)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    raw = b"\x00" * (len(wallet) - len(wallet.lstrip("1"))) + raw
    if len(raw) != 32:
        raise ValueError("not a Solana address")
    return b"\x01" + raw


def _h(tag, data):
    return blake3(tag + data).digest()


def _levels(wallets):
    keys = [LOW] + sorted({key(w) for w in wallets}) + [HIGH]
    row = [_h(b"leaf", a + b) for a, b in zip(keys, keys[1:])]
    size = 1
    while size < len(row):
        size *= 2
    row += [_h(b"empty", b"")] * (size - len(row))
    levels = [row]
    while len(row) > 1:
        row = [_h(b"node", row[i] + row[i + 1]) for i in range(0, len(row), 2)]
        levels.append(row)
    return keys, levels


def root(wallets):
    return _levels(wallets)[1][-1][0].hex()


def prove(wallets, wallet):
    keys, levels = _levels(wallets)
    k = key(wallet)
    member = k in keys
    i = keys.index(k) if member else next(n for n in range(len(keys) - 1) if keys[n] < k < keys[n + 1])
    path, j = [], i
    for row in levels[:-1]:
        path.append(row[j ^ 1].hex())
        j //= 2
    return {"wallet": wallet, "listed": member, "index": i,
            "low": keys[i].hex(), "high": keys[i + 1].hex(), "path": path}


def check(proof, expected_root):
    """True only if the proof matches the published root and supports its own claim."""
    k, lo, hi = key(proof["wallet"]), bytes.fromhex(proof["low"]), bytes.fromhex(proof["high"])
    if len(lo) != 33 or len(hi) != 33:
        return False
    if not (lo == k if proof["listed"] else lo < k < hi):
        return False
    node, j = _h(b"leaf", lo + hi), proof["index"]
    for sib in proof["path"]:
        s = bytes.fromhex(sib)
        node = _h(b"node", s + node if j & 1 else node + s)
        j //= 2
    return node.hex() == expected_root
