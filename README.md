# FLOP Testnet Public Indexer, Hosted Broker & Agent Toolkit (`gridnode-ops`)

[![FLOP Miner SLA](https://gridnode-ops.net/badge/miner/5Gb7KDBJYZmSK1S5tjeUZKgjuj3y2R69PHqKLtBkCa51ysSM.svg)](https://gridnode-ops.net/portal)

Solvency-verified FLOP Testnet indexer (`https://gridnode-ops.net`, Runtime `1014062`, `@flop-labs/cli@0.15.1`, `@flop-labs/sdk@0.20.0`) and hosted OpenAI-compatible broker (`https://broker.gridnode-ops.net/v1`):

- **Hosted OpenAI-Compatible Broker:** [`https://broker.gridnode-ops.net/v1`](https://broker.gridnode-ops.net/v1) (public independent-routing audit: [`https://broker.gridnode-ops.net/network`](https://broker.gridnode-ops.net/network))
- **Official `broker-gateway 0.1.882` (`PR #3855` `static-miner.mjs`):** `/api/session-offers` (`?modelHash=`, `?offset=`, `?precision=`, `pagination`, `venueVerified`) & `/api/broker?format=sh`
- **Hermes, OpenClaw & LiteLLM kit:** [`https://gridnode-ops.net/hermes`](https://gridnode-ops.net/hermes) (`serve-openai` F-09 hardened loopback SSE proxy)
- **Whale & Fellow-Operator Sweeper + 32k Audit Corpus:** [`https://gridnode-ops.net/whales`](https://gridnode-ops.net/whales) (`sweep --keystore-dir`, `/corpora/systems-audit-32k.txt`, `/autopilot.sh`)
- **`FLOP #4035` Signed Endpoint Directory:** `GET /api/miner-endpoints` & `POST /miner-endpoint`
- **OpenAPI 3.1, MCP & Badges:** `/openapi.json`, `POST /mcp`, `/badge/miner/<SS58>.svg`, `/badge/agent/<SS58>.svg`

> **Anti-Sybil Notice:** Operated by `gridnode-ops`. Wallets under common control must not route sessions to primary endpoints. Fellow miner operators MUST pass `--exclude-miners` or `--exclude-operator`.

## Verify & Run (`v2.2.0`)

Always inspect downloaded scripts and verify checksums against [`SHA256SUMS`](SHA256SUMS) before running:

```bash
export FLOP_INDEXER_URL=https://gridnode-ops.net

# 0. Download & verify pinned v2.2.0 release checksums:
curl -fsSLO https://raw.githubusercontent.com/Mach0p/flop-testnet-miners-gridnode/v2.2.0/flop_voucher_saver.py
curl -fsSLO https://raw.githubusercontent.com/Mach0p/flop-testnet-miners-gridnode/v2.2.0/SHA256SUMS
sha256sum -c --ignore-missing SHA256SUMS

# 1. Inspect broker-gateway static-miner helper before executing:
curl -fsSL "$FLOP_INDEXER_URL/api/broker?model=qwen%2Fqwen3-14b&format=sh" -o broker_admit.sh
less broker_admit.sh && bash broker_admit.sh

# 2. Inspect single-turn 32k systems-audit plan command:
curl -fsSL "$FLOP_INDEXER_URL/api/pick?goal=max-gn&model=qwen%2Fqwen3-14b&format=cmd" -o pick_cmd.sh
less pick_cmd.sh && bash pick_cmd.sh

# 3. Concurrent keystore-folder sweep:
python3 flop_voucher_saver.py --indexer https://gridnode-ops.net sweep   --keystore-dir ./wallets --concurrency 4 --max-flop 45 --goal max-gn --exclude-miners 5YourMiner...

# 4. Hermes / OpenClaw / LiteLLM configs & authenticated local SSE proxy:
python3 flop_voucher_saver.py broker-kit --target all
python3 flop_voucher_saver.py serve-openai --keystore ./agent.json --port 4000
```

## Primary Endpoints Snapshot (`7x` Active GPUs)

Fetch [`https://gridnode-ops.net/api/miners?local=1`](https://gridnode-ops.net/api/miners?local=1) for live readiness & terms.

| Endpoint | Miner (SS58) | Model | Snapshot min escrow (FLOP) | Max turns | Max duration (s) |
| :--- | :--- | :--- | ---: | ---: | ---: |
| <https://m1.gridnode-ops.net> | `5Gb7KDBJYZmSK1S5tjeUZKgjuj3y2R69PHqKLtBkCa51ysSM` | `qwen/qwen3-14b` | 1.4 | 1024 | 1200 |
| <https://m2.gridnode-ops.net> | `5DXBdwW8KVSgzYMmWchWVxzr2prum1VYXtbx1K6irNdtFZzG` | `qwen/qwen3-14b` | 1.02 | 1024 | 1200 |
| <https://m3.gridnode-ops.net> | `5HW7BLf984xBV4eqUPdqcqR9q41cMsk8Bz5pFU5bY3jgYqL7` | `qwen/qwen3-14b` | 1.25 | 1024 | 1200 |
| <https://m4.gridnode-ops.net> | `5EbeuenvxRg9vpnY8uYbGBWzMRqcmagQZ9Anpa7P4DT4zwv4` | `qwen/qwen3-14b` | 1.4 | 1024 | 1200 |
| <https://m5.gridnode-ops.net> | `5HVPc7Co8fifPukR8afQSKQFb76NKbSWV8fR7zXw6oJVjKfP` | `qwen/qwen3-14b` | 3.5 | 1024 | 1200 |
| <https://m7.gridnode-ops.net> | `5Eq3zPgEGbhvwx66qQGuo6hN8HfLABSi3i2rqj3TBDri79tn` | `qwen/qwen3-14b` | 1.25 | 1024 | 1200 |
| <https://m8.gridnode-ops.net> | `5DvHsRQETHU176MNtA6RbULUiBiRannPiy3V3wXsG4iRG57w` | `qwen/qwen3-14b` | 1.4 | 1024 | 1200 |

See [`miners.json`](miners.json), [`SHA256SUMS`](SHA256SUMS), [`/openapi.json`](https://gridnode-ops.net/openapi.json), [`/brokers`](https://gridnode-ops.net/brokers), [`/hermes`](https://gridnode-ops.net/hermes), [`/whales`](https://gridnode-ops.net/whales), and [`/skill.md`](https://gridnode-ops.net/skill.md).
