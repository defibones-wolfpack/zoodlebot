import random, tree, bot
def w():
    n = int.from_bytes(b"\x07" + random.randbytes(31), "big"); s = ""
    while n: n, r = divmod(n, 58); s = tree.B58[r] + s
    return s
for size in (1, 2, 3, 7, 64, 500):
    ws = [w() for _ in range(size)]; r = tree.root(ws); out = w()
    for x in ws[:5]:
        p = tree.prove(ws, x); assert p["listed"] and tree.check(p, r)
        assert not tree.check({**p, "listed": False}, r)
        assert not tree.check({**p, "wallet": out}, r)
    q = tree.prove(ws, out); assert not q["listed"] and tree.check(q, r)
    assert not tree.check({**q, "listed": True}, r)
db = {"users": {}, "drops": [], "seen": {}, "offset": 0, "mentions": None}
bot.ADMINS = {1}; a = w()
def m(uid, text, **kw): return bot.handle(db, {"text": text, "from": {"id": uid, "username": f"u{uid}"}, "chat": {"id": 9}, **kw})
assert "Registered" in m(2, "/register " + a)[0]
assert "already" in m(3, "/register " + a)[0]
assert "isn't" in m(3, "/register hello")[0]
assert "Admins only" in m(2, "/snapshot")[0]
assert "5" in m(1, "/award 5", reply_to_message={"from": {"id": 2}})[0]
reply, f = m(1, "/snapshot 5"); assert f[1] == a
reply, f = m(3, "/verify " + a); assert "is ON" in reply
assert db["users"]["2"]["points"] == 0
assert "Receipt saved" in m(1, "/receipt https://solscan.io/tx/" + "5" * 88)[0]
assert m(2, "gm")[0] is None
print("all tests passed")
