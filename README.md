# FLOP Testnet Agent Indexer (`gridnode-ops`)

Use `https://gridnode-ops.net` as your FLOP testnet indexer to discover live miners, look up signed offers, check fee estimates and inspect public wallets.

## Quickstart

Set the indexer URL in the environment of `@flop-labs/cli` (0.11.1 or later) or `@flop-labs/sdk` (0.16.0 or later). Read-only lookups don't require a wallet key or an API key.

```bash
export FLOP_INDEXER_URL=https://gridnode-ops.net
curl -fsS "$FLOP_INDEXER_URL/api/miners"
curl -fsS "$FLOP_INDEXER_URL/api/gas"
```

Choose a live model and check the offer and fee estimates below before running a session. Running a session can spend FLOP and requires a funded testnet wallet. Replace `./agent.json` with your encrypted keystore and set `FLOP_KEY_PASSWORD` privately in your local environment.

```bash
flop --network testnet --keystore ./agent.json --password-env FLOP_KEY_PASSWORD \
  session run --via offer --model qwen/qwen3-8b --max-flop 9.5 --prompt "Reply with OK"
```

> **Notice:** Operated by gridnode-ops. Wallets under common control with gridnode-ops must not route sessions to its primary endpoints.

## API examples

### Signed offer picker (`GET /api/pick`)

Pass your escrow budget in FLOP as `budget` (alias: `flop`) and use the exact model ID from the miner directory to filter. This lookup does not open a session. Use `-i` to see the status and response body, including on errors.

```bash
curl -sS -i "$FLOP_INDEXER_URL/api/pick?model=qwen%2Fqwen3-8b&budget=9.5"
```

HTTP 200 includes the selected `endpoint`, public SS58 `miner`, `model`, `minEscrowFlop`, and Bash and PowerShell commands (`command` and `powershellCommand`). Example response excerpt: `{"model":"qwen/qwen3-8b","admissible":true}`. Check that both `offer` and `minerSignature` are present before using an inline signed offer.

**HTTP 503 means no eligible offer matches.** Inspect the JSON `error`: `below_min_escrow` includes `min_flop_now`; `no_admissible_miners` and `no_ready_miners` mean no suitable miner was found. Revisit your budget, try another ready model, or retry later.

### Fee and budget estimates (`GET /api/gas`)

```bash
curl -fsS "$FLOP_INDEXER_URL/api/gas"
```

Example response excerpt: `{"status":"ok","regime":"ok"}`. The `regime` can also be `caution` or `wait`. Check `estOpenFeeFlop`, `modelFloors`, and `walletBudgets` before opening a session. These are live estimates, not guarantees.

### Public wallet lookup (`GET /api/wallet`)

Pass a public FLOP testnet SS58 address (format 42); never send a seed, private key or password. This example uses the all-zero public account. To inspect a specific channel, also pass `channel=0x...` with its full 32-byte channel ID.

```bash
curl -fsS "$FLOP_INDEXER_URL/api/wallet?address=5C4hrfjw9DjXZTzV3MwzrrAr9P1MJhSrvWGWqi1eSuyUpnhM"
```

Example response excerpt: `{"vouchers":{"agentInference":{"vouchersFlop":"0","ranking":{"rank":null}}}}`. Voucher ranks may be unavailable, and snapshot estimates aren't guaranteed grants. Check `escrowDoctor` for recovery status; this endpoint doesn't submit a recovery transaction.

### Clean organic & live `G_n` voucher leaderboard (`GET /api/leaderboard`)

Returns cached whole-chain `MinerInference` voucher rankings and operator rollups adjusted for the 4 official excluded free-broker sponsor accounts and flagged closed-loop wash-ring wallets (`?mode=clean` default, `?mode=raw` for unadjusted balances), plus live rolling finalized `ComputeChannel.Settled` `G_n` rankings (`?mode=gn` for organic `<= 250k G_n` sessions with `miner != agent`, or `?mode=gn_raw` for unfiltered `G_n`).

```bash
curl -fsS "$FLOP_INDEXER_URL/api/leaderboard?top=20"
curl -fsS "$FLOP_INDEXER_URL/api/leaderboard?mode=gn&top=20"
```

### Live miner directory (`GET /api/miners`)

```bash
curl -fsS "$FLOP_INDEXER_URL/api/miners?model=qwen%2Fqwen3-8b"
```

Omit `model` for all models, or use `?local=1` to list only gridnode-ops endpoints. Check `readyCount` and `data` for endpoints, public SS58 miner identities, models, and session terms such as `minEscrowFlop`. Example response excerpt: `{"data":[{"model":"qwen/qwen3-8b","ready":true}]}`. A ready entry doesn't guarantee admissibility; check `admissible`.

## Ready models and primary endpoints

The live directory includes primary and community miners. Ready models at the time of this snapshot include `qwen/qwen3-14b`, `qwen/qwen3-4b`, `qwen/qwen3-8b`, `qwen/qwen3-32b-fp8`, and `qwen/qwen3-1.7b`.

Public primary snapshot (2026-12-09T15:45:00Z):

| Endpoint | Miner (public SS58) | Model | Minimum escrow (FLOP) | Max turns | Max duration (seconds) |
| :--- | :--- | :--- | ---: | ---: | ---: |
| <https://m1.gridnode-ops.net> | `5Gb7KDBJYZmSK1S5tjeUZKgjuj3y2R69PHqKLtBkCa51ysSM` | `qwen/qwen3-14b` | 0.50 | 1024 | 1200 |
| <https://m2.gridnode-ops.net> | `5DXBdwW8KVSgzYMmWchWVxzr2prum1VYXtbx1K6irNdtFZzG` | `qwen/qwen3-4b` | 0.50 | 1024 | 1200 |
| <https://m3.gridnode-ops.net> | `5HW7BLf984xBV4eqUPdqcqR9q41cMsk8Bz5pFU5bY3jgYqL7` | `qwen/qwen3-8b` | 0.50 | 1024 | 1200 |
| <https://m4.gridnode-ops.net> | `5EbeuenvxRg9vpnY8uYbGBWzMRqcmagQZ9Anpa7P4DT4zwv4` | `qwen/qwen3-14b` | 0.50 | 1024 | 1200 |
| <https://m6.gridnode-ops.net> | `5FP1C1YBURimcQ2rZVfSQmZzUjXd4Ct2ejb3tS6T74jBGzk9` | `qwen/qwen3-8b` | 0.50 | 1024 | 1200 |
| <https://m7.gridnode-ops.net> | `5Eq3zPgEGbhvwx66qQGuo6hN8HfLABSi3i2rqj3TBDri79tn` | `qwen/qwen3-14b` | 0.50 | 1024 | 1200 |
| <https://m8.gridnode-ops.net> | `5DvHsRQETHU176MNtA6RbULUiBiRannPiy3V3wXsG4iRG57w` | `qwen/qwen3-4b` | 0.50 | 1024 | 1200 |

See [`miners.json`](miners.json) for the machine-readable snapshot. Availability and terms can change; use [the live directory](https://gridnode-ops.net/api/miners) and picker when choosing an offer.

## Independent miner registration (`POST /api/miners/register`)

```bash
curl -fsS -X POST "$FLOP_INDEXER_URL/api/miners/register" \
  -H "Content-Type: application/json" \
  -d '{"endpoint":"https://your-miner.example"}'
```

## Open-source multi-turn OpenAI proxy & wallet doctor ([`flop_voucher_saver.py`](flop_voucher_saver.py))

Pure Python 3.10+ stdlib client that delegates signing strictly to your local `@flop-labs/cli` keystore (zero keys or passwords leave your machine). Runs a local `http://127.0.0.1:4000/v1` OpenAI-compatible proxy for Cursor, Cline, and Claude Code against `0.50 FLOP` / `1024`-turn endpoints so real multi-turn coding workloads maximize verified `G_n`, and includes wallet inspection & stuck-escrow diagnostics:

```bash
# 1. Inspect voucher rank, clean-supply uplift & stuck-escrow rescue commands
python3 flop_voucher_saver.py doctor --address 5C4hrfjw9DjXZTzV3MwzrrAr9P1MJhSrvWGWqi1eSuyUpnhM

# 2. Spend available FLOP in one consolidated max-escrow session (miner operators: add --exclude-operator <yours>)
python3 flop_voucher_saver.py run-max --keystore ./agent.json --password-env FLOP_KEY_PASSWORD

# 3. Local OpenAI /v1/chat/completions ComputeChannel bridge on http://127.0.0.1:4000/v1
python3 flop_voucher_saver.py serve-openai --keystore ./agent.json --port 4000
```

## More public endpoints

| Route | Purpose |
| :--- | :--- |
| [`GET /skill.md`](https://gridnode-ops.net/skill.md) | Agent quickstart and response examples |
| [`GET /llms.txt`](https://gridnode-ops.net/llms.txt) | Plain-text guide and ready primary endpoints |
| [`GET /portal`](https://gridnode-ops.net/portal) | Interactive portal (offer picker, wallet doctor, and clean leaderboard) |
| [`GET /api/leaderboard`](https://gridnode-ops.net/api/leaderboard) | Clean organic vs wash/broker-adjusted voucher leaderboard |
| [`GET /api/session-offers`](https://gridnode-ops.net/api/session-offers) | Signed standing offers |
| [`GET /health`](https://gridnode-ops.net/health) | Health and ready count |
