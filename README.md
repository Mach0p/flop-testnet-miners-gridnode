# FLOP Testnet Agent Indexer (`gridnode-ops`)

Use `https://gridnode-ops.net` as your FLOP testnet indexer to discover live miners, build multi-miner `G_n` farming plans, look up signed offers, check fee estimates, and inspect public wallets.

## Quickstart (`G_n`-Optimized `Qwen3-14B`)

Set the indexer URL in the environment of `@flop-labs/cli` (0.11.1 or later) or `@flop-labs/sdk` (0.16.0 or later). Read-only lookups don't require a wallet key or an API key.

```bash
export FLOP_INDEXER_URL=https://gridnode-ops.net
curl -fsS "$FLOP_INDEXER_URL/api/miners?model=qwen%2Fqwen3-14b"
curl -fsS "$FLOP_INDEXER_URL/api/plan?budget=10"
```

Under the Dec 9 `min(escrow, G_n * 2e-8)` scoring rule, `qwen/qwen3-14b` (`30 G_n/tok`) with `--max-tokens 2048` earns ~6.5x higher `G_n` per session than 4B models. Replace `./agent.json` with your encrypted keystore and set `FLOP_KEY_PASSWORD` privately in your local environment:

```bash
flop --network testnet --keystore ./agent.json --password-env FLOP_KEY_PASSWORD \
  session run --via offer --model qwen/qwen3-14b --max-flop 1.95 --max-tokens 2048 \
  --prompt "Write a comprehensive ~1,200-word systems engineering specification for a verifiable decentralized inference protocol."
```

> **Notice:** Operated by gridnode-ops. Wallets under common control with gridnode-ops must not route sessions to its primary endpoints.

## API examples

### Signed offer picker (`GET /api/pick`) & Multi-miner `G_n` planner (`GET /api/plan`)

Pass your escrow budget in FLOP as `budget` (alias: `flop`) and filter by `model`. Use `GET /api/plan?budget=10` to split a daily 10 FLOP faucet claim into 5 diverse `qwen/qwen3-14b` tranches across distinct miner SS58 identities (`~325k` estimated `G_n` per claim):

```bash
curl -sS -i "$FLOP_INDEXER_URL/api/pick?model=qwen%2Fqwen3-14b&budget=1.95"
curl -fsS "$FLOP_INDEXER_URL/api/plan?budget=10"
```

HTTP 200 includes the selected `endpoint`, public SS58 `miner`, `model`, `gnPerToken`, `estimatedSessionGn`, `minEscrowFlop`, and Bash and PowerShell commands (`command` and `powershellCommand`). Check that both `offer` and `minerSignature` are present before using an inline signed offer.

**HTTP 503 means no eligible offer matches.** Inspect the JSON `error`: `below_min_escrow` includes `min_flop_now`; `no_admissible_miners` and `no_ready_miners` mean no suitable miner was found.

### Fee and budget estimates (`GET /api/gas`)

```bash
curl -fsS "$FLOP_INDEXER_URL/api/gas"
```

Check `regime` (`ok`, `caution`, or `wait`), `estOpenFeeFlop`, `modelFloors`, and `walletBudgets` before opening a session.

### Public wallet `G_n` & stuck-escrow lookup (`GET /api/wallet`)

Pass a public FLOP testnet SS58 address (format 42); never send a seed, private key, or password. Inspects rolling `G_n` velocity & `#3326` `>250k` prefill outlier safety, Agent (`0%` TGE / `3:1` spend-to-unlock), Miner, and Validator (`D-0539`) status, plus stuck-escrow rescue commands:

```bash
curl -fsS "$FLOP_INDEXER_URL/api/wallet?address=5C4hrfjw9DjXZTzV3MwzrrAr9P1MJhSrvWGWqi1eSuyUpnhM"
```

### Live `G_n` & clean organic voucher leaderboard (`GET /api/leaderboard`)

Returns live rolling finalized `ComputeChannel.Settled` `G_n` rankings (`?mode=gn` for organic `<= 250k G_n` sessions with `miner != agent`, or `?mode=gn_raw` for unfiltered `G_n`), plus cached whole-chain `MinerInference` voucher rankings (`?mode=clean` default, `?mode=raw` unadjusted):

```bash
curl -fsS "$FLOP_INDEXER_URL/api/leaderboard?mode=gn&top=20"
curl -fsS "$FLOP_INDEXER_URL/api/leaderboard?mode=clean&top=20"
```

### Live miner directory (`GET /api/miners`)

```bash
curl -fsS "$FLOP_INDEXER_URL/api/miners?model=qwen%2Fqwen3-14b"
```

Omit `model` for all models, or use `?local=1` to list only gridnode-ops endpoints.

## Ready models and primary endpoints

Public primary snapshot (`2026-12-11T17:00:00Z`, `10x` active calibrated endpoints: `8x qwen/qwen3-14b` at `30 G_n/tok` + `2x qwen/qwen3-8b` at `17 G_n/tok`, dynamic load-stepped offers starting at `1.45 FLOP`):

| Endpoint | Miner (public SS58) | Model | Minimum escrow floor (FLOP) | Max turns | Max duration (seconds) |
| :--- | :--- | :--- | ---: | ---: | ---: |
| <https://m1.gridnode-ops.net> | `5Gb7KDBJYZmSK1S5tjeUZKgjuj3y2R69PHqKLtBkCa51ysSM` | `qwen/qwen3-14b` | 1.85 | 1024 | 1200 |
| <https://m2.gridnode-ops.net> | `5DXBdwW8KVSgzYMmWchWVxzr2prum1VYXtbx1K6irNdtFZzG` | `qwen/qwen3-14b` | 1.85 | 1024 | 1200 |
| <https://m3.gridnode-ops.net> | `5HW7BLf984xBV4eqUPdqcqR9q41cMsk8Bz5pFU5bY3jgYqL7` | `qwen/qwen3-14b` | 1.85 | 1024 | 1200 |
| <https://m4.gridnode-ops.net> | `5EbeuenvxRg9vpnY8uYbGBWzMRqcmagQZ9Anpa7P4DT4zwv4` | `qwen/qwen3-14b` | 1.85 | 1024 | 1200 |
| <https://m5.gridnode-ops.net> | `5HVPc7Co8fifPukR8afQSKQFb76NKbSWV8fR7zXw6oJVjKfP` | `qwen/qwen3-14b` | 1.85 | 1024 | 1200 |
| <https://m6.gridnode-ops.net> | `5FP1C1YBURimcQ2rZVfSQmZzUjXd4Ct2ejb3tS6T74jBGzk9` | `qwen/qwen3-14b` | 1.85 | 1024 | 1200 |
| <https://m7.gridnode-ops.net> | `5Eq3zPgEGbhvwx66qQGuo6hN8HfLABSi3i2rqj3TBDri79tn` | `qwen/qwen3-14b` | 1.45 | 1024 | 1200 |
| <https://m8.gridnode-ops.net> | `5DvHsRQETHU176MNtA6RbULUiBiRannPiy3V3wXsG4iRG57w` | `qwen/qwen3-14b` | 1.45 | 1024 | 1200 |
| <https://m11.gridnode-ops.net> | `5CrPuWviRPJADT42wcRCHxnkvSUQShSbE1P5nfB6ZUYHSsKp` | `qwen/qwen3-8b` | 1.65 | 1024 | 1200 |
| <https://m12.gridnode-ops.net> | `5CG6j9c7AZMwZTJ6dCmP2cBBEqtEwCL9eF5EwdFa9tmQp16N` | `qwen/qwen3-8b` | 1.65 | 1024 | 1200 |

Fetch [`https://gridnode-ops.net/api/miners?local=1`](https://gridnode-ops.net/api/miners?local=1) and `/api/session-offers` for real-time readiness and current load-stepped terms. See [`miners.json`](miners.json) for the machine-readable snapshot.

## Independent miner registration (`POST /api/miners/register`)

```bash
curl -fsS -X POST "$FLOP_INDEXER_URL/api/miners/register" \
  -H "Content-Type: application/json" \
  -d '{"endpoint":"https://your-miner.example"}'
```

## Open-source `G_n` farmer, SSE OpenAI proxy & MCP server ([`flop_voucher_saver.py`](flop_voucher_saver.py))

Pure Python 3.10+ stdlib client that delegates signing strictly to your local `@flop-labs/cli` keystore (zero keys or passwords leave your machine). Includes `farm-gn` (`5x` diverse `Qwen3-14B` tranches per `10 FLOP` claim), SSE-streaming `http://127.0.0.1:4000/v1` proxy for Cursor/Cline/Claude Code, wallet `G_n` & stuck-escrow diagnostics, and a zero-dependency stdio `mcp` server:

```bash
# 1. Inspect rolling G_n, #3326 safety, rank & stuck-escrow rescue commands
python3 flop_voucher_saver.py doctor --address 5C4hrfjw9DjXZTzV3MwzrrAr9P1MJhSrvWGWqi1eSuyUpnhM

# 2. Run up to 5 diverse ~1.95 FLOP Qwen3-14B tranches (miner operators: add --exclude-operator <yours>)
python3 flop_voucher_saver.py farm-gn --keystore ./agent.json --password-env FLOP_KEY_PASSWORD

# 3. Local SSE-streaming OpenAI /v1/chat/completions ComputeChannel proxy on http://127.0.0.1:4000/v1
python3 flop_voucher_saver.py serve-openai --keystore ./agent.json --port 4000

# 4. Native stdio MCP server for Claude Code / Cursor / Windsurf
python3 flop_voucher_saver.py mcp
```

## More public endpoints

| Route | Purpose |
| :--- | :--- |
| [`GET /skill.md`](https://gridnode-ops.net/skill.md) | Agent quickstart and response examples |
| [`GET /llms.txt`](https://gridnode-ops.net/llms.txt) | Plain-text guide and ready primary endpoints |
| [`GET /portal`](https://gridnode-ops.net/portal) | Interactive portal (offer picker, 10F planner, wallet doctor, and live `G_n` leaderboard) |
| [`GET /api/plan?budget=10`](https://gridnode-ops.net/api/plan?budget=10) | Multi-miner `Qwen3-14B` `G_n` farming script generator |
| [`GET /api/leaderboard?mode=gn`](https://gridnode-ops.net/api/leaderboard?mode=gn) | Live rolling `G_n` & clean wash/broker-adjusted voucher leaderboard |
| [`GET /api/session-offers`](https://gridnode-ops.net/api/session-offers) | Signed standing offers |
| [`GET /health`](https://gridnode-ops.net/health) | Health and ready count |
