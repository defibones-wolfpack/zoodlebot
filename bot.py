"""ZoodleBot: Telegram bot for $ZOODLES. Never holds keys and never sends funds."""
import io, json, os, re, tarfile, threading, time, urllib.request, uuid
import tree

TOKEN = os.environ.get("BOT_TOKEN", "")
ADMINS = {int(x) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()}
CHAT_ID = os.environ.get("CHAT_ID", "")   # group that gets repo updates
COIN = os.environ.get("COIN_ADDRESS", "")
DATA = os.environ.get("DATA_FILE", "data.json")
REPO = "zcash/pqzcash"
PAGES = ["ragu-pcs/zoodles.md", "ragu-pcs/zoodles-epoch-set.md", "ragu-pcs/zoodles-messages.md"]
LOCK = threading.Lock()


def load():
    try:
        with open(DATA) as f:
            return json.load(f)
    except FileNotFoundError:
        return {"users": {}, "drops": [], "seen": {}, "offset": 0, "mentions": None}


def save(db):
    with open(DATA + ".tmp", "w") as f:
        json.dump(db, f, indent=1)
    os.replace(DATA + ".tmp", DATA)


EARN = """Ways to earn points \U0001F35C
3 pts - Original meme or artwork
3 pts - Explain Zoodles in your own words, with the source
2 pts - Original post about $ZOODLES on X (say you are earning $ZOODLES for it)
2 pts - Find a real bug or suggest a ZoodleBot feature we use
1 pt - Help a newcomer or answer a question
1 pt - Report a scam or fake admin

Send your work in the group. An admin awards points by replying to it.
Spam, copies and price promises earn nothing. Check your total with /me."""

HELP = """ZoodleBot
/earn - ways to earn points
/top - lifetime leaderboard
/register WALLET - sign up with your public Solana address
/me - your wallet and points
/verify WALLET - proof that a wallet is on or off the latest airdrop list
/drops - past airdrops, fingerprints and receipts
/zoodles - what Zoodles is
/ca - official contract address
Admins will never DM you first. Never share a private key or seed phrase."""

ABOUT = """Zoodles is a proposed post-quantum shielded protocol in Zcash research. It is not live, and its own notes say it probably won't be what Zcash deploys in the short term.
$ZOODLES is a community meme coin inspired by it. Not affiliated with Zcash. The coin is not post-quantum or private.
Source: https://github.com/zcash/pqzcash/blob/main/ragu-pcs/zoodles.md"""


def handle(db, msg):
    """Return (reply_text, (filename, content) or None)."""
    words = msg.get("text", "").split()
    if not words or not words[0].startswith("/"):
        return None, None
    cmd, args = words[0].split("@")[0].lower(), words[1:]
    user = msg["from"]
    uid, name = str(user["id"]), user.get("username") or user.get("first_name", "member")
    admin = user["id"] in ADMINS

    if cmd in ("/start", "/help"):
        return HELP, None
    if cmd == "/earn":
        return EARN, None
    if cmd == "/top":
        rows = sorted(((u.get("lifetime", u["points"]), u.get("name", "member")) for u in db["users"].values()), reverse=True)
        rows = [r for r in rows if r[0] > 0][:10]
        if not rows:
            return "No scores yet. See /earn", None
        return "Top contributors (lifetime)\n" + "\n".join(f"{i}. {n}: {p}" for i, (p, n) in enumerate(rows, 1)), None
    if cmd == "/zoodles":
        n = db.get("mentions")
        return ABOUT + (f"\nMentions of 'zoodle' in the repo: {n}" if n else ""), None
    if cmd == "/ca":
        return COIN or "Not set yet. Check the pinned message.", None
    if cmd == "/id":
        return f"Your Telegram ID: {uid}\nThis chat: {msg['chat']['id']}", None
    if cmd == "/register":
        if not args:
            return "Use: /register YOUR_WALLET_ADDRESS", None
        try:
            tree.key(args[0])
        except ValueError:
            return "That isn't a Solana wallet address.", None
        if any(u.get("wallet") == args[0] and i != uid for i, u in db["users"].items()):
            return "That wallet is already registered to someone else.", None
        u = db["users"].setdefault(uid, {"points": 0})
        u.update(wallet=args[0], name=name)
        return f"Registered, @{name}. Points: {u['points']}", None
    if cmd == "/me":
        u = db["users"].get(uid)
        if not u:
            return "You're not registered. Use /register", None
        return f"Wallet: {u.get('wallet', 'none yet')}\nPoints: {u['points']}\nLifetime score: {u.get('lifetime', u['points'])}", None
    if cmd == "/drops":
        if not db["drops"]:
            return "No airdrop lists yet.", None
        return "\n\n".join(
            f"Drop {n}: {len(d['wallets'])} wallets\nRoot: {d['root']}\nReceipts: {', '.join(d['receipts']) or 'none yet'}"
            for n, d in list(enumerate(db["drops"], 1))[-5:]), None
    if cmd == "/verify":
        if not db["drops"] or not args:
            return "Use: /verify WALLET (works after the first snapshot)", None
        d = db["drops"][-1]
        try:
            p = tree.prove(d["wallets"], args[0])
        except ValueError:
            return "That isn't a Solana wallet address.", None
        state = "ON" if p["listed"] else "NOT on"
        return (f"{args[0]} is {state} the list for drop {len(db['drops'])}.\nRoot: {d['root']}",
                ("proof.json", json.dumps(p, indent=1)))

    if cmd not in ("/award", "/snapshot", "/list", "/receipt"):
        return None, None
    if not admin:
        return "Admins only.", None
    if cmd == "/award":
        target = msg.get("reply_to_message", {}).get("from")
        if not target or target.get("is_bot") or not args or not re.fullmatch(r"-?\d{1,4}", args[0]):
            return "Reply to a member's message with: /award 5", None
        u = db["users"].setdefault(str(target["id"]), {"points": 0})
        u["lifetime"] = max(0, u.get("lifetime", u["points"]) + int(args[0]))   # never reset by drops
        u["points"] = max(0, u["points"] + int(args[0]))
        u["name"] = target.get("username") or target.get("first_name", "member")
        note = "" if u.get("wallet") else " They still need to /register."
        return f"Points now: {u['points']}.{note}", None
    if cmd == "/snapshot":
        need = int(args[0]) if args and args[0].isdigit() else 1
        wallets = sorted(u["wallet"] for u in db["users"].values() if u.get("wallet") and u["points"] >= need)
        if not wallets:
            return f"No registered wallets with at least {need} points.", None
        db["drops"].append({"root": tree.root(wallets), "wallets": wallets, "receipts": [], "min_points": need})
        for u in db["users"].values():   # points that counted are spent
            if u.get("wallet") in wallets:
                u.setdefault("lifetime", u["points"])
                u["points"] = 0
        d = db["drops"][-1]
        return (f"Drop {len(db['drops'])} list locked: {len(wallets)} wallets with {need}+ points.\nRoot: {d['root']}",
                (f"drop{len(db['drops'])}.txt", "\n".join(wallets)))
    if not db["drops"]:
        return "No airdrop lists yet.", None
    if cmd == "/list":
        return "Latest list", ("latest.txt", "\n".join(db["drops"][-1]["wallets"]))
    if not args or not re.fullmatch(r"https://solscan\.io/tx/[1-9A-HJ-NP-Za-km-z]{64,90}", args[0]):
        return "Use: /receipt https://solscan.io/tx/...", None
    db["drops"][-1]["receipts"].append(args[0])
    return "Receipt saved.", None


def api(method, fields, file=None):
    url = f"https://api.telegram.org/bot{TOKEN}/{method}"
    if file:
        b = uuid.uuid4().hex
        body = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                        for k, v in fields.items())
        body += (f'--{b}\r\nContent-Disposition: form-data; name="document"; filename="{file[0]}"\r\n'
                 f"Content-Type: text/plain\r\n\r\n{file[1]}\r\n--{b}--\r\n").encode()
        req = urllib.request.Request(url, body, {"Content-Type": f"multipart/form-data; boundary={b}"})
    else:
        req = urllib.request.Request(url, json.dumps(fields).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["result"]


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "zoodlebot"}), timeout=60) as r:
        return r.read()


def count_mentions(tar_bytes):
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as t:
        return sum(t.extractfile(m).read().lower().count(b"zoodle") for m in t if m.isfile())


def watch():
    """Every 30 min: announce new commits to the Zoodles pages and refresh the mention count."""
    while True:
        try:
            news, latest = [], {}
            for path in PAGES:
                c = json.loads(fetch(f"https://api.github.com/repos/{REPO}/commits?path={path}&per_page=1"))
                if c:
                    latest[path] = (c[0]["sha"], c[0]["commit"]["message"].splitlines()[0], c[0]["html_url"])
            n = count_mentions(fetch(f"https://codeload.github.com/{REPO}/tar.gz/refs/heads/main"))
            with LOCK:
                db = load()
                for path, (sha, title, url) in latest.items():
                    if db["seen"].get(path) not in (None, sha):
                        news.append(f"Zoodles page updated: {path}\n{title}\n{url}")
                    db["seen"][path] = sha
                db["mentions"] = n
                save(db)
            for text in news:
                if CHAT_ID:
                    api("sendMessage", {"chat_id": CHAT_ID, "text": text})
        except Exception as e:
            print("watcher:", type(e).__name__, e)
        time.sleep(1800)


def main():
    if not TOKEN or not ADMINS:
        raise SystemExit("Set BOT_TOKEN and ADMIN_IDS first (see README).")
    threading.Thread(target=watch, daemon=True).start()
    print("ZoodleBot running")
    while True:
        try:
            for up in api("getUpdates", {"offset": load()["offset"], "timeout": 30}):
                msg = up.get("message")
                with LOCK:
                    db = load()
                    try:
                        reply, file = handle(db, msg) if msg else (None, None)
                    except Exception as e:   # one bad message must not jam the queue
                        print("message:", type(e).__name__, e)
                        db, reply, file = load(), None, None
                    db["offset"] = up["update_id"] + 1
                    save(db)
                if reply:
                    to = {"chat_id": msg["chat"]["id"]}
                    api("sendMessage", {**to, "text": reply})
                    if file:
                        api("sendDocument", to, file)
        except Exception as e:
            print("error:", type(e).__name__, e)   # never print the URL: it contains the token
            time.sleep(5)


if __name__ == "__main__":
    main()
