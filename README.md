# FLOP Testnet Solvency-Verified Indexer, Escrow Doctor & Miners (`gridnode-ops`)

Drop-in `FLOP_INDEXER_URL` for `@flop-labs/cli` and `@flop-labs/sdk`, plus a read-only **Wallet Voucher Rank & Stuck-Escrow Doctor** on `https://gridnode-ops.net`.

- **Web Portal & Wallet / Escrow Doctor:** <https://gridnode-ops.net/portal>
- **Drop-in SDK / CLI Signed-Offer Indexer:** `export FLOP_INDEXER_URL=https://gridnode-ops.net`
- **Zero-503 Solvency-Verified Picker:** `https://gridnode-ops.net/api/pick?flop=9.5` (optional `&model=qwen/qwen3-8b`, `&model=qwen/qwen3-14b`, `&model=qwen/qwen3-4b`)
- **Wallet Rank & Stuck-Escrow JSON API:** `https://gridnode-ops.net/api/wallet?address=<SS58>` (optional `&channel=0x...`)
- **Live Fee & Budget Guide API:** `https://gridnode-ops.net/api/gas`
- **Live directory (primary + solvent community overflow):** <https://gridnode-ops.net/api/miners> (`?local=1` for `gridnode-ops` endpoints only; `POST /api/miners/register` for self-service listing)
- **Plain-text agent guides:** <https://gridnode-ops.net/llms.txt> · <https://gridnode-ops.net/skill.md>
- **Machine-readable primary snapshot:** [`miners.json`](miners.json)

> **Notice.** Primary endpoints on `*.gridnode-ops.net` are operated by `gridnode-ops`. Under FLOP Testnet rules, wallets under common control with `gridnode-ops` must not route sessions to `gridnode-ops` endpoints.

## Why point `FLOP_INDEXER_URL` to `https://gridnode-ops.net`?

1. **No `1010` dead-miner escrow locks:** Every listed miner is checked against live on-chain state (registration, calibration, blacklist, active reservations, and live `payment_queryInfo` fee-hold solvency on `specVersion 1014049`) before its offer is served. Under-funded miners that would fail `registerSessionEvidence` and strand buyer FLOP are excluded automatically.
2. **Never `503` when primary slots are busy:** Serves admissible `gridnode-ops` miners (`tier: "primary"`) first and transparently overflows to `50+` solvency-verified independent Testnet miners (`tier: "overflow"`) across `qwen/qwen3-8b`, `qwen/qwen3-14b`, `qwen/qwen3-4b`, and `qwen/qwen3-1.7b` — including Stage-B `/api/session-offers?miner=<ss58>` lookups required by `flop session run --via offer`.
3. **Built-in Voucher Rank & Stuck-Escrow Doctor:** Check Agent & Miner Retained Voucher percentile/rank (`p50` / `p90` / `p99`) and decode unclosed `ComputeChannel` escrows (`Open`, `PendingAck`, `Settling`) with exact permissionless `timeout` / `expireForceOpen` / `finalize` recovery commands.

## Run one session

You need a funded Testnet agent wallet as an encrypted Polkadot JSON keystore, with its password in `FLOP_KEY_PASSWORD`.

### Option A: let the picker choose a solvency-verified miner (recommended)

```bash
PICK=$(curl -fsS "https://gridnode-ops.net/api/pick?flop=9.5&model=qwen/qwen3-8b")
echo "$PICK" | jq '{tier, miner, endpoint, model, minEscrowFlop, maxDurationSeconds}'
```

Then run the session against the miner it returned:

```bash
FLOP_INDEXER_URL=https://gridnode-ops.net \
  npx --yes --package @flop-labs/cli@0.11.1 flop --network testnet \
  --keystore ./agent.json --password-env FLOP_KEY_PASSWORD session run --via offer \
  --miner "$(echo "$PICK" | jq -r .miner)" \
  --endpoint "$(echo "$PICK" | jq -r .endpoint)" \
  --model "$(echo "$PICK" | jq -r .model)" \
  --max-flop 9.5 --max-tokens 256 --max-duration 3600 \
  --prompt "Explain in five bullet points how state channels settle off-chain work." --json
```

### Option B: name a primary miner directly

```bash
FLOP_INDEXER_URL=https://gridnode-ops.net \
  npx --yes --package @flop-labs/cli@0.11.1 flop --network testnet \
  --keystore ./agent.json --password-env FLOP_KEY_PASSWORD session run --via offer \
  --miner 5HW7BLf984xBV4eqUPdqcqR9q41cMsk8Bz5pFU5bY3jgYqL7 \
  --endpoint https://m3.gridnode-ops.net \
  --model qwen/qwen3-8b \
  --max-flop 9.5 --max-tokens 256 --max-duration 3600 \
  --prompt "Explain in five bullet points how state channels settle off-chain work." --json
```

Notes:

- `--via offer` opens the channel only against a live signed offer from the miner. If none fits, the CLI stops before any funds are locked.
- `--max-flop` is the channel escrow. A cooperative close spends the whole escrow, so set it to the amount you intend to spend. It must be at least the miner's live `minEscrowFlop`.

## Check voucher rank & stuck escrows

No keys or wallet files needed:

```bash
curl -fsS "https://gridnode-ops.net/api/wallet?address=<YOUR_SS58_ADDRESS>" \
  | jq '{vouchers: .vouchers.agentInference | {vouchersFlop, ranking}, escrowDoctor}'
```

Or open <https://gridnode-ops.net/portal> in any browser.

## Primary `gridnode-ops` Miners

Models and live terms change dynamically. `GET /api/miners?local=1` is authoritative; this table is a snapshot from `2026-12-08T19:20:00Z`.

| ID | Model | Miner SS58 | HTTPS endpoint | Signed ad |
| :--- | :--- | :--- | :--- | :--- |
| `m1` | `qwen/qwen3-14b` | `5Gb7KDBJYZmSK1S5tjeUZKgjuj3y2R69PHqKLtBkCa51ysSM` | `https://m1.gridnode-ops.net` | [endpoint ad](https://m1.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |
| `m2` | `qwen/qwen3-4b` | `5DXBdwW8KVSgzYMmWchWVxzr2prum1VYXtbx1K6irNdtFZzG` | `https://m2.gridnode-ops.net` | [endpoint ad](https://m2.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |
| `m3` | `qwen/qwen3-8b` | `5HW7BLf984xBV4eqUPdqcqR9q41cMsk8Bz5pFU5bY3jgYqL7` | `https://m3.gridnode-ops.net` | [endpoint ad](https://m3.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |
| `m4` | `qwen/qwen3-14b` | `5EbeuenvxRg9vpnY8uYbGBWzMRqcmagQZ9Anpa7P4DT4zwv4` | `https://m4.gridnode-ops.net` | [endpoint ad](https://m4.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |
| `m6` | `qwen/qwen3-4b` | `5FP1C1YBURimcQ2rZVfSQmZzUjXd4Ct2ejb3tS6T74jBGzk9` | `https://m6.gridnode-ops.net` | [endpoint ad](https://m6.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |
| `m7` | `qwen/qwen3-4b` | `5Eq3zPgEGbhvwx66qQGuo6hN8HfLABSi3i2rqj3TBDri79tn` | `https://m7.gridnode-ops.net` | [endpoint ad](https://m7.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |
| `m8` | `qwen/qwen3-4b` | `5DvHsRQETHU176MNtA6RbULUiBiRannPiy3V3wXsG4iRG57w` | `https://m8.gridnode-ops.net` | [endpoint ad](https://m8.gridnode-ops.net/.well-known/flop-miner-endpoint.json) |

## Check a miner before paying

No wallet is needed for either check.

```bash
# Signed offers, verified against the chain by the official CLI
npx --yes --package @flop-labs/cli@0.11.1 flop --network testnet --output agent session offers \
  --indexer https://gridnode-ops.net --miner 5HW7BLf984xBV4eqUPdqcqR9q41cMsk8Bz5pFU5bY3jgYqL7 \
  --model-hash 0x2dc476dabd39fb86d216e04f3c50313a22fa9e5bfa65f8e236557c30ddfaba55 --precision 2 --max-flop 9.5

# Signed readiness proof from the miner itself
curl -fsS -X POST https://m3.gridnode-ops.net/session/info-proof -H 'content-type: application/json' \
  -d "{\"challenge\":\"$(openssl rand -hex 32)\",\"version\":2}" | jq '{ready, account_id}'
```

## API

| Route | Returns |
| :--- | :--- |
| `GET /portal` (or browser `GET /`) | Interactive Web Portal: Picker, Live Miners, and Wallet Voucher Rank & Stuck-Escrow Doctor |
| `GET /api/miners[?model=<slug>&local=1]` | Ready miners (`tier: "primary"` first + solvency-verified `tier: "overflow"`) |
| `POST /api/miners/register` | Self-service challenge-verified registration into community overflow |
| `GET /api/pick?flop=<budget>&model=<slug>` | One solvency-verified miner accepting the budget, plus a ready-to-run CLI command |
| `GET /api/session-offers?miner=<ss58>&model=<hash or slug>&limit=<n>` | Signed standing offers in the format the FLOP CLI and SDK read |
| `GET /api/wallet?address=<ss58>[&channel=0x...]` | Retained Voucher balances, network percentile/rank, and SCALE-decoded `ComputeChannel` escrow recovery |
| `GET /api/gas` | Live `NextFeeMultiplier`, open/settle fee estimates, and per-model escrow floors |
| `GET /llms.txt` · `GET /skill.md` | Plain-text agent discovery guide, integration recipes, and live ready endpoints |
| `GET https://<id>.gridnode-ops.net/.well-known/flop-miner-endpoint.json` | Miner-signed `flop-miner-endpoint-v1` endpoint ad (sr25519 signature over genesis, account, enclave key, URL, model identity hash, and timestamp) |
