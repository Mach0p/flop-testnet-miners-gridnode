# FLOP Testnet Solvency-Verified Indexer, Fee Advisor & Escrow Doctor (`gridnode-ops`)

Drop-in `FLOP_INDEXER_URL` for `@flop-labs/cli` (`>=0.11.1`) and `@flop-labs/sdk` (`>=0.16.0`), live **`1014049` Fee & Affordability Advisor** (`/api/gas`), **AI Agent Skill** (`/skill.md`), **Self-Service Community Miner Opt-In** (`POST /api/miners/register`), and bookmarkable **Wallet Voucher Rank, Implied Grant & Stuck-Escrow Doctor** on `https://gridnode-ops.net`.

- **Interactive Web Portal (Picker + Fee Pulse + Wallet Doctor):** <https://gridnode-ops.net/portal> (bookmarkable `?wallet=<SS58>`)
- **Drop-in SDK / CLI Signed-Offer Indexer:** `export FLOP_INDEXER_URL=https://gridnode-ops.net`
- **AI Agent Skill Manifest (`Claude Code`, `Codex`, `OpenClaw`, `Hermes`):** <https://gridnode-ops.net/skill.md>
- **1-Call Solvency-Verified Picker (inline signed `offer` + Bash/PowerShell CLI):** `https://gridnode-ops.net/api/pick?budget=9.5` (optional `&model=qwen/qwen3-8b`, `&model=qwen/qwen3-14b`, `&model=qwen/qwen3-4b`)
- **Pre-Flight Chain Fee & Model-Floor Advisor:** <https://gridnode-ops.net/api/gas>
- **Wallet Rank, Implied Grant & Stuck-Escrow JSON API:** `https://gridnode-ops.net/api/wallet?address=<SS58>` (optional `&channel=0x...`)
- **Live Directory (`primary` + solvent community `overflow`):** <https://gridnode-ops.net/api/miners> (`?local=1` for `gridnode-ops` endpoints only)
- **Self-Service Independent Miner Overflow Registration:** `POST https://gridnode-ops.net/api/miners/register` (`{"endpoint":"https://your-miner.example[:port]"}`)
- **Plain-text LLM Guide:** <https://gridnode-ops.net/llms.txt>
- **Machine-readable Primary Snapshot:** [`miners.json`](miners.json)

> **Notice.** Primary endpoints on `*.gridnode-ops.net` are operated by `gridnode-ops`. Under FLOP Testnet rules, wallets under common control with `gridnode-ops` must not route sessions to `gridnode-ops` endpoints.

## Why point `FLOP_INDEXER_URL` to `https://gridnode-ops.net`?

1. **Live runtime `1014049` `payment_queryInfo` solvency filtering (no `1010` dead-miner escrow locks):** Every listed miner is checked against live finalized state (`MinerStaking.Miners`, `BenchmarkBurstCaps`, `Blacklist`, non-expired `MinerCapacityReservations`, and dynamic `payment_queryInfo` evidence-hold + settlement burn headroom) plus a `<0.005 FLOP` planck-unit dust guard before its offer is served.
2. **Zero-`503` multi-operator overflow (`CORS: *`, no API key):** Serves admissible `gridnode-ops` miners (`tier: "primary"`) first and transparently overflows across `50+` solvency-verified independent community miners (`tier: "overflow"`) across `qwen/qwen3-8b`, `qwen/qwen3-14b`, `qwen/qwen3-4b`, and `qwen/qwen3-32b-fp8` — including Stage-B `/api/session-offers?miner=<ss58>&minExpiry=...` resolution used by `flop session run --via offer`.
3. **1-Call Signed Offer Picker + Pre-Flight Fee Advisor:** `GET /api/pick?budget=<flop>` (`flop` or `budget` param) returns the picked miner, inline `offer` + `minerSignature`, and ready-to-run Bash & Windows PowerShell commands; `GET /api/gas` reports `regime` (`ok` | `caution` | `wait`), lowest escrow floor per model, and `1F–25F` wallet channel budgets.
4. **Bookmarkable Voucher Rank, Implied Grant & Stuck-Escrow Doctor:** Check `Agent Inference` & `Miner Inference` Retained Vouchers, percentile/rank (`p50` / `p90` / `p99`), snapshot-implied Mainnet FLOP pool share, and decode unclosed `ComputeChannel` escrows (`Open`, `PendingAck`, `Settling`) with 1-click permissionless `timeout` / `expireForceOpen` / `finalize` recovery commands.

## Run one session (`@flop-labs/cli@0.11.1`)

You need a funded Testnet agent wallet as an encrypted Polkadot JSON keystore, with its password in `FLOP_KEY_PASSWORD`.

```bash
PICK=$(curl -fsS "https://gridnode-ops.net/api/pick?budget=9.5&model=qwen/qwen3-8b")
echo "$PICK" | jq '{tier, miner, endpoint, model, minEscrowFlop, maxDurationSeconds}'

FLOP_INDEXER_URL=https://gridnode-ops.net   npx --yes --package @flop-labs/cli@0.11.1 flop --network testnet   --keystore ./agent.json --password-env FLOP_KEY_PASSWORD session run --via offer   --miner "$(echo "$PICK" | jq -r .miner)"   --endpoint "$(echo "$PICK" | jq -r .endpoint)"   --model "$(echo "$PICK" | jq -r .model)"   --max-flop 9.5 --max-tokens 256 --max-duration 1200   --prompt "Explain in five bullet points how state channels settle off-chain work." --json
```

## Independent Miner Operators: Self-Service Overflow Registration

Independent calibrated Testnet miners (standard `443` or custom HTTPS ports `>=1024`) can verify `/session/info-proof` + `/session/offer` + on-chain solvency and list in `overflow` immediately with no form or wait:

```bash
curl -fsS -X POST "https://gridnode-ops.net/api/miners/register"   -H "Content-Type: application/json"   -d '{"endpoint":"https://your-miner.example:443"}' | jq
```

*(Read-only `/session/info-proof` + `/session/offer` probes only; zero force-open fallback or paid test sessions.)*

## API

| Route | Returns |
| :--- | :--- |
| `GET /portal` (or browser `GET /`) | Interactive Web Portal: Live Fee Pulse, Multi-OS Connect, Smart Picker, Filterable Miners, and Bookmarkable `?wallet=<SS58>` Doctor |
| `GET /skill.md` | Markdown Agent Skill specification for autonomous coding/Testnet agents |
| `GET /api/gas` | Live `specVersion`, `feeMultiplier`, `regime` (`ok`/`caution`/`wait`), per-model floors, and `1F–25F` wallet budgets |
| `GET /api/miners[?model=<slug>&local=1]` | Ready miners (`tier: "primary"` first + solvency-verified `tier: "overflow"`) |
| `POST /api/miners/register` | Challenge-verified self-service independent miner overflow registration |
| `GET /api/pick?budget=<flop>&model=<slug>` | One solvency-verified miner, inline signed `offer` + `minerSignature`, and Bash + PowerShell CLI commands |
| `GET /api/session-offers?miner=<ss58>&model=<hash or slug>&limit=<n>` | Signed standing offers in `@flop-labs/sdk` format |
| `GET /api/wallet?address=<ss58>[&channel=0x...]` | Retained Voucher balances, percentile/rank, snapshot-implied pool share, and `ComputeChannel` escrow recovery |
| `GET /llms.txt` | Plain-text agent discovery guide and live ready endpoints |
| `GET /health`, `GET /healthz`, `GET /live` | Health, ready counts, and model breakdown |
| `GET https://<id>.gridnode-ops.net/.well-known/flop-miner-endpoint.json` | Miner-signed `flop-miner-endpoint-v1` endpoint ad |
