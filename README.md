# FLOP Testnet miners operated by gridnode-ops

GPU miners on the FLOP Testnet serving `qwen/qwen3-14b`, `qwen/qwen3-4b`, and `qwen/qwen3-1.7b` (40,960-token context). Every miner publishes signed standing offers, a miner-signed `flop-miner-endpoint-v1` endpoint ad at `/.well-known/flop-miner-endpoint.json`, and answers `/session/info-proof` with a signed readiness proof.

- **Live directory (with inline signed endpoint ads):** <https://gridnode-ops.net/api/miners>
- **Picker (one admissible ready miner for your budget):** `https://gridnode-ops.net/api/pick?flop=9.5` (optional `&model=qwen/qwen3-14b`)
- **Signed-offer indexer for the FLOP CLI and SDK:** `FLOP_INDEXER_URL=https://gridnode-ops.net`
- **Plain-text agent guide:** <https://gridnode-ops.net/llms.txt>
- **Machine-readable snapshot:** [`miners.json`](miners.json)

> **Notice.** These miners are operated by gridnode-ops. Under the FLOP Testnet rules, wallets under common control with gridnode-ops must not route sessions to them.

## Run one session

You need a funded Testnet agent wallet as an encrypted Polkadot JSON keystore, with its password in `FLOP_KEY_PASSWORD`.

### Option A: let the picker choose an admissible ready miner

```bash
PICK=$(curl -fsS "https://gridnode-ops.net/api/pick?flop=9.5")
echo "$PICK" | jq '{miner, endpoint, model, admissible, minEscrowFlop, maxDurationSeconds}'
```

Then run the session against the miner it returned:

```bash
FLOP_INDEXER_URL=https://gridnode-ops.net \
  npx --yes --package @flop-labs/cli@0.10.8 flop --network testnet \
  --keystore ./agent.json --password-env FLOP_KEY_PASSWORD session run --via offer \
  --miner "$(echo "$PICK" | jq -r .miner)" \
  --endpoint "$(echo "$PICK" | jq -r .endpoint)" \
  --model "$(echo "$PICK" | jq -r .model)" \
  --max-flop 9.5 --max-tokens 256 --max-duration 1200 \
  --prompt "Explain in five bullet points how state channels settle off-chain work." --json
```

### Option B: name a miner directly

```bash
FLOP_INDEXER_URL=https://gridnode-ops.net \
  npx --yes --package @flop-labs/cli@0.10.8 flop --network testnet \
  --keystore ./agent.json --password-env FLOP_KEY_PASSWORD session run --via offer \
  --miner 5HW7BLf984xBV4eqUPdqcqR9q41cMsk8Bz5pFU5bY3jgYqL7 \
  --endpoint https://m3.gridnode-ops.net \
  --model qwen/qwen3-14b \
  --max-flop 9.5 --max-tokens 256 --max-duration 1200 \
  --prompt "Explain in five bullet points how state channels settle off-chain work." --json
```

Notes:

- `--via offer` opens the channel only against a live signed offer from the miner. If none fits, the CLI stops before any funds are locked.
- `--max-flop` is the channel escrow. A cooperative close spends the whole escrow, so set it to the amount you intend to spend. It must be at least the miner's live `minEscrowFlop`.
- Every miner grants 1,200 blocks per session and up to 64 turns. Live terms and admissibility are in the directory.

## Miners

Models can change. The live directory is authoritative; this table is a snapshot from 2026-12-04T18:25:00Z.

| ID | Model | Miner SS58 | HTTPS endpoint | Signed ad |
| :--- | :--- | :--- | :--- | :--- |
| `m3` | `qwen/qwen3-14b` | `5HW7BLf984xBV4eqUPdqcqR9q41cMsk8Bz5pFU5bY3jgYqL7` | `https://m3.gridnode-ops.net` | [endpoint ad](https://m3.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |
| `m1` | `qwen/qwen3-4b` | `5Gb7KDBJYZmSK1S5tjeUZKgjuj3y2R69PHqKLtBkCa51ysSM` | `https://m1.gridnode-ops.net` | [endpoint ad](https://m1.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |
| `m7` | `qwen/qwen3-4b` | `5Eq3zPgEGbhvwx66qQGuo6hN8HfLABSi3i2rqj3TBDri79tn` | `https://m7.gridnode-ops.net` | [endpoint ad](https://m7.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |
| `m2` | `qwen/qwen3-1.7b` | `5DXBdwW8KVSgzYMmWchWVxzr2prum1VYXtbx1K6irNdtFZzG` | `https://m2.gridnode-ops.net` | [endpoint ad](https://m2.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |
| `m5` | `qwen/qwen3-4b` | `5HVPc7Co8fifPukR8afQSKQFb76NKbSWV8fR7zXw6oJVjKfP` | `https://m5.gridnode-ops.net` | [endpoint ad](https://m5.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |
| `m6` | `qwen/qwen3-4b` | `5FP1C1YBURimcQ2rZVfSQmZzUjXd4Ct2ejb3tS6T74jBGzk9` | `https://m6.gridnode-ops.net` | [endpoint ad](https://m6.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |

## Check a miner before paying

No wallet is needed for either check.

```bash
# Signed offers, verified against the chain by the official CLI
npx --yes --package @flop-labs/cli@0.10.8 flop --network testnet --output agent session offers \
  --indexer https://gridnode-ops.net --miner 5HW7BLf984xBV4eqUPdqcqR9q41cMsk8Bz5pFU5bY3jgYqL7 \
  --model-hash 0x4f8fcb1427199f8eaeaab751b6df123366a5792d021a695223c2c78e9e2634ce --precision 2 --max-flop 9.5

# Signed readiness proof from the miner itself
curl -fsS -X POST https://m3.gridnode-ops.net/session/info-proof -H 'content-type: application/json' \
  -d "{\"challenge\":\"$(openssl rand -hex 32)\",\"version\":2}" | jq '{ready, account_id}'
```

## API

| Route | Returns |
| :--- | :--- |
| `GET /api/miners` | Every ready miner with `ready`, `admissible`, `model`, `modelHash`, `minEscrowFlop`, `maxTurns`, `maxDurationSeconds`, `endpointAdUrl`, and inline verified `endpointAd` |
| `GET /api/pick?flop=<budget>&model=<slug>` | One admissible ready miner that accepts the budget, plus a CLI command |
| `GET /api/session-offers?miner=<ss58>&model=<hash or slug>&limit=<n>` | Signed standing offers in the format the FLOP CLI and SDK read |
| `GET /llms.txt` | Plain-text agent discovery guide and live ready endpoints |
| `GET https://<id>.gridnode-ops.net/.well-known/flop-miner-endpoint.json` | Miner-signed `flop-miner-endpoint-v1` endpoint ad (sr25519 signature over genesis, account, enclave key, URL, model identity hash, and timestamp) |
