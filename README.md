# ZoodleBot

A Telegram bot for the $ZOODLES community meme coin: points, a leaderboard, and airdrop lists anyone can verify.

Inspired by the sorted Merkle tree in the Zoodles design notes from Zcash's post-quantum research
(https://github.com/zcash/pqzcash). This project is not affiliated with or endorsed by Zcash, and it
does not implement the Zoodles protocol. It does not make any token private or post-quantum.

## How verification works
`/snapshot` locks the sorted list of eligible wallets and publishes its BLAKE3 Merkle root.
`/verify WALLET` returns a proof that the wallet is, or is not, on that list:

    python verify.py proof.json PUBLISHED_ROOT

A proof does not show that points were awarded fairly or that tokens were sent.
The bot never holds keys or sends funds.

## Run it
    pip install -r requirements.txt
    BOT_TOKEN=... ADMIN_IDS=123456 python bot.py

Optional: CHAT_ID (group for repo updates), COIN_ADDRESS.
Keep your token and data.json out of version control.

## Commands
/register, /me, /earn, /top, /verify, /drops, /zoodles, /ca
Admins: /award, /snapshot, /list, /receipt
