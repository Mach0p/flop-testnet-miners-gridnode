"""FLOP Testnet G_n Farmer, Wallet Doctor, SSE OpenAI Proxy & Stdio MCP Server.

Pure Python 3.10+ stdlib utility for FLOP Testnet agent operators and developers.
Never transmits private keys or passwords over the network: read-only diagnostics
use public SS58 lookups on FLOP_INDEXER_URL (default: https://gridnode-ops.net),
and session execution invokes the official local `@flop-labs/cli` binary against
your local encrypted keystore.

Commands:
  python flop_voucher_saver.py doctor --address <SS58>
      Inspect rolling G_n & #3326 outlier safety, Agent (3:1) / Miner / Validator
      D-0539 status, and print 1-command rescues for stuck ComputeChannel escrows.

  python flop_voucher_saver.py farm-gn --keystore ./agent.json [--max-tranches 5]
      Splits spendable FLOP (e.g. 10 FLOP daily faucet grant) into up to 5 diverse
      ~1.95 FLOP Qwen3-14B (30 G_n/tok, --max-tokens 2048) sessions across distinct
      miners — maximizing verified G_n under min(escrow, G_n * 2e-8) & #405 safety.

  python flop_voucher_saver.py run-max --keystore ./agent.json [--address <SS58>]
      Runs a single consolidated high-G_n Qwen3-14B session via FLOP_INDEXER_URL.

  python flop_voucher_saver.py farm --keystore ./agent.json [--interval 1200]
      Zero-drift loop checking fee regime + spendable FLOP every N seconds and
      running diverse Qwen3-14B G_n tranches automatically when eligible.

  python flop_voucher_saver.py serve-openai --keystore ./agent.json [--port 4000]
      Local http://127.0.0.1:4000/v1 OpenAI-compatible proxy (both JSON and
      `stream: true` SSE) for Cursor, Cline, Claude Code, OpenClaw, and `openai` SDK.

  python flop_voucher_saver.py mcp
      Zero-dependency stdio MCP server exposing FLOP miner discovery, G_n planning,
      wallet doctor, and live G_n leaderboard tools to Claude Code / Cursor / Windsurf.

  python flop_voucher_saver.py selftest
      Offline unit + mock HTTP + SSE + MCP tests (zero network or wallet required).

Anti-self-dealing:
  Miner operators MUST pass `--exclude-operator <name>` or set `FLOP_EXCLUDE_DOMAINS`
  / `FLOP_EXCLUDE_MINERS` so their own agent wallet never routes to their own miners.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

DEFAULT_INDEXER_URL = "https://gridnode-ops.net"
DEFAULT_NETWORK = "testnet"
DEFAULT_MODEL = "qwen/qwen3-14b"
DEFAULT_MAX_TOKENS = 2048
MIN_STARTER_TRANCHE_FLOP = 0.50
TARGET_GN_TRANCHE_FLOP = 1.95
MAX_SINGLE_SESSION_FLOP = 25.0
MIN_FEE_RESERVE_FLOP = 0.15

GN_WORKLOAD_PROMPTS: tuple[str, ...] = (
    "Write a comprehensive ~1,200-word systems engineering specification for a verifiable decentralized inference protocol with cryptographic receipt commitments, deterministic decode verification, bounded channel timeouts, and dispute evidence custody.",
    "Design in ~1,200 words an OpenAI-compatible local proxy that maps multi-turn coding sessions onto state-channel inference endpoints with streaming SSE chunking, automatic session renewal, and fail-closed counterparty verification.",
    "Produce a ~1,200-word quantitative distributed-systems analysis comparing BFT finality committees, erasure-coded data-availability shard custody, and optimistic spot-audit sampling under adversarial network partitions.",
    "Write a detailed ~1,200-word technical architecture guide for PagedAttention KV-cache memory planning, continuous batching, and deterministic BF16 vs FP8 token generation across open-weight transformer models.",
    "Architect in ~1,200-word detail a zero-custody autonomous agent treasury controller that enforces per-channel escrow bounds, counterparty diversity across independent providers, and automatic timeout recovery.",
)


def _http_get_json(url: str, timeout: float = 10.0) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "flop-voucher-saver/2.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            body = json.loads(raw) if raw.strip() else {"error": f"http_{e.code}"}
        except Exception:
            body = {"error": f"http_{e.code}", "detail": raw[:200]}
        return e.code, body


def _parse_csv_set(raw: str) -> set[str]:
    return {x.strip().lower() for x in str(raw or "").split(",") if x.strip()}


def is_endpoint_excluded(
    miner_row: dict[str, Any],
    excl_domains: set[str],
    excl_miners: set[str],
    excl_operators: set[str],
) -> bool:
    miner_ss58 = str(miner_row.get("miner") or "").strip().lower()
    if miner_ss58 and miner_ss58 in excl_miners:
        return True
    op = str(miner_row.get("operator") or "").strip().lower()
    if op and op in excl_operators:
        return True
    ep = str(miner_row.get("endpoint") or "").strip().rstrip("/").lower()
    host = (urllib.parse.urlsplit(ep).hostname or "").strip().lower()
    for d in excl_domains:
        if host == d or host.endswith(f".{d}"):
            return True
    return False


def compute_optimal_tranche(
    spendable_flop: float,
    est_open_fee_flop: float = 0.015,
    min_tranche_flop: float = 0.85,
    max_tranche_flop: float = MAX_SINGLE_SESSION_FLOP,
) -> dict[str, Any]:
    """Single-session tranche helper (preserved for run-max compatibility)."""
    spend = max(0.0, float(spendable_flop or 0.0))
    fee_est = max(0.005, float(est_open_fee_flop or 0.015))
    reserve = round(max(MIN_FEE_RESERVE_FLOP, fee_est * 3.5), 4)
    avail = round(max(0.0, spend - reserve), 4)
    if avail + 1e-9 < float(min_tranche_flop):
        return {
            "eligible": False,
            "spendable_flop": spend,
            "fee_reserve_flop": reserve,
            "tranche_flop": 0.0,
            "reason": f"available {avail:.3f} FLOP < min tranche {min_tranche_flop:.2f} FLOP (after {reserve:.3f}F fee reserve)",
        }
    tranche = round(min(float(max_tranche_flop), avail), 2)
    if tranche + reserve > spend + 1e-9:
        tranche = round(max(float(min_tranche_flop), spend - reserve - 0.005), 2)
    return {
        "eligible": tranche >= float(min_tranche_flop),
        "spendable_flop": spend,
        "fee_reserve_flop": reserve,
        "tranche_flop": tranche,
        "expected_agent_vouchers": round(tranche, 2),
        "reason": "ok",
    }


def compute_gn_tranches(
    spendable_flop: float,
    est_open_fee_flop: float = 0.02,
    min_tranche_flop: float = MIN_STARTER_TRANCHE_FLOP,
    max_tranches: int = 5,
) -> dict[str, Any]:
    """Split spendable FLOP into up to N diverse Qwen3-14B tranches to maximize G_n & #405 diversity."""
    spend = max(0.0, float(spendable_flop or 0.0))
    fee_per = max(0.02, float(est_open_fee_flop or 0.02) * 2.2)
    n = max(1, min(int(max_tranches), 6))
    while n > 1:
        resv = max(MIN_FEE_RESERVE_FLOP, round(fee_per * n, 4))
        if (spend - resv) / n >= max(min_tranche_flop, 1.25 if n >= 3 else min_tranche_flop):
            break
        n -= 1
    reserve = round(max(MIN_FEE_RESERVE_FLOP, fee_per * n), 4)
    avail = round(max(0.0, spend - reserve), 4)
    if avail + 1e-9 < float(min_tranche_flop):
        return {
            "eligible": False,
            "spendable_flop": spend,
            "fee_reserve_flop": reserve,
            "tranche_count": 0,
            "per_tranche_flop": 0.0,
            "reason": f"available {avail:.3f} FLOP < min tranche {min_tranche_flop:.2f} FLOP",
        }
    per_t = round(min(MAX_SINGLE_SESSION_FLOP, avail / n) - 0.005, 2)
    per_t = max(round(float(min_tranche_flop), 2), per_t)
    if per_t * n + reserve > spend + 1e-9:
        per_t = round((spend - reserve) / n, 2)
    return {
        "eligible": per_t >= float(min_tranche_flop),
        "spendable_flop": spend,
        "fee_reserve_flop": reserve,
        "tranche_count": n,
        "per_tranche_flop": per_t,
        "estimated_total_gn": n * 30 * (DEFAULT_MAX_TOKENS + 140),
        "reason": "ok",
    }


def list_eligible_miners(
    indexer_url: str,
    budget_flop: float,
    model: str = "",
    excl_domains: set[str] | None = None,
    excl_miners: set[str] | None = None,
    excl_operators: set[str] | None = None,
) -> tuple[int, list[dict[str, Any]]]:
    base = indexer_url.rstrip("/")
    ed = excl_domains or set()
    em = excl_miners or set()
    eo = excl_operators or set()
    excl_primary_indexer = (
        "gridnode-ops" in eo
        or any("gridnode-ops.net" in d for d in ed)
    )
    qs: dict[str, str] = {}
    if excl_primary_indexer:
        qs["all"] = "1"
    if model:
        qs["model"] = model
    url = f"{base}/api/miners" + (f"?{urllib.parse.urlencode(qs)}" if qs else "")
    st, m_body = _http_get_json(url)
    if st != 200:
        return st, []
    rows = m_body.get("data") or []
    indexer_op = str(m_body.get("operator") or "").strip().lower()
    candidates: list[dict[str, Any]] = []
    for r in rows:
        if not isinstance(r, dict) or r.get("admissible") is False or not r.get("ready"):
            continue
        row_op = str(r.get("operator") or (indexer_op if r.get("tier") == "primary" else "")).strip()
        enriched = {**r, "operator": row_op}
        if is_endpoint_excluded(enriched, ed, em, eo):
            continue
        try:
            fl = float(r.get("minEscrowFlop") or 999999.0)
        except ValueError:
            continue
        if fl <= budget_flop + 1e-9:
            candidates.append({**enriched, "_floor": fl})
    candidates.sort(key=lambda x: (0 if x.get("tier") == "primary" else 1, x["_floor"]))
    return 200, candidates


def select_best_miner(
    indexer_url: str,
    budget_flop: float,
    model: str = "",
    excl_domains: set[str] | None = None,
    excl_miners: set[str] | None = None,
    excl_operators: set[str] | None = None,
) -> tuple[int, dict[str, Any]]:
    base = indexer_url.rstrip("/")
    ed = excl_domains or set()
    em = excl_miners or set()
    eo = excl_operators or set()
    if not (ed or em or eo):
        qs = {"budget": f"{budget_flop:.4f}".rstrip("0").rstrip(".")}
        if model:
            qs["model"] = model
        return _http_get_json(f"{base}/api/pick?{urllib.parse.urlencode(qs)}")

    st, candidates = list_eligible_miners(base, budget_flop, model=model, excl_domains=ed, excl_miners=em, excl_operators=eo)
    if st != 200:
        return st, {"error": f"miners_http_{st}"}
    if not candidates:
        return 503, {"error": "no_non_excluded_miners_within_budget", "budgetFlop": budget_flop}
    best = candidates[0]
    return 200, {
        "status": "ok",
        "miner": best["miner"],
        "endpoint": best["endpoint"],
        "model": best["model"],
        "minEscrowFlop": best["minEscrowFlop"],
        "maxDurationSeconds": best.get("maxDurationSeconds") or 1200,
    }


def resolve_keystore_address(keystore_path: str) -> str:
    try:
        with open(keystore_path, encoding="utf-8") as fh:
            data = json.load(fh)
        addr = str(data.get("address") or "").strip()
        if addr.startswith("5") and len(addr) >= 45:
            return addr
    except Exception:
        pass
    return ""


def run_cli_session(
    *,
    flop_bin: str,
    indexer_url: str,
    network: str,
    keystore_path: str,
    password_env: str,
    miner_ss58: str,
    endpoint: str,
    model: str,
    budget_flop: float,
    max_duration_sec: int,
    prompt: str,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    dry_run: bool = False,
) -> tuple[int, str]:
    budget_str = f"{budget_flop:.4f}".rstrip("0").rstrip(".")
    cmd = [
        flop_bin,
        "--network",
        network,
        "--keystore",
        keystore_path,
        "--password-env",
        password_env,
        "session",
        "run",
        "--via",
        "offer",
        "--miner",
        miner_ss58,
        "--endpoint",
        endpoint,
        "--model",
        model,
        "--max-flop",
        budget_str,
        "--max-tokens",
        str(max(16, int(max_tokens or DEFAULT_MAX_TOKENS))),
    ]
    if int(max_duration_sec or 1200) < 3600:
        cmd.extend(["--max-duration", str(int(max_duration_sec))])
    cmd.extend(["--prompt", prompt])
    if dry_run:
        return 0, " ".join(cmd)
    env = dict(os.environ)
    env["FLOP_INDEXER_URL"] = indexer_url.rstrip("/")
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=360)
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    return proc.returncode, (out if proc.returncode == 0 else f"{out}\n{err}".strip())


def cmd_doctor(args: argparse.Namespace) -> int:
    base = args.indexer.rstrip("/")
    addr = (args.address or "").strip() or (resolve_keystore_address(args.keystore) if args.keystore else "")
    if not addr:
        print("[x] Pass --address <SS58> or --keystore <path>", file=sys.stderr)
        return 1
    st_g, gas = _http_get_json(f"{base}/api/gas")
    st_w, wal = _http_get_json(f"{base}/api/wallet?{urllib.parse.urlencode({'address': addr})}")
    st_l, lb = _http_get_json(f"{base}/api/leaderboard?top=5")
    if st_w != 200:
        print(f"[x] Wallet lookup failed ({st_w}): {wal}", file=sys.stderr)
        return 1

    ag_v = ((wal.get("vouchers") or {}).get("agentInference") or {})
    mi_v = ((wal.get("vouchers") or {}).get("minerInference") or {})
    doc = wal.get("escrowDoctor") or {}
    val_info = wal.get("validator") or {}
    gn_act = wal.get("gnActivity") or {}
    ss = (lb.get("supplySummary") or {}) if st_l == 200 else {}
    uplift = (((ss.get("impliedFlopPerVoucher") or {}).get("cleanOrganic") or {}).get("upliftRatio")) or 1.0

    print(f"=== FLOP G_n Wallet & Stuck-Escrow Doctor ({base}) ===")
    print(f"Address         : {addr}")
    print(f"Agent Vouchers  : {ag_v.get('vouchersFlop', '0')} V (rank: {(ag_v.get('ranking') or {}).get('rank')} | 0% TGE liquid, 3:1 spend-to-unlock)")
    print(f"Miner Vouchers  : {mi_v.get('vouchersFlop', '0')} V (clean-supply uplift: {uplift}x vs raw)")
    if val_info.get("isRegisteredValidator"):
        print(f"Validator Seat  : {val_info.get('bondedStakeFlop')} FLOP bonded (D-0539: 50% block rewards liquid, 1.20M seated floor)")
    if gn_act:
        g_side = gn_act.get("asMiner") or gn_act.get("asAgent") or {}
        print(
            f"Rolling G_n     : {g_side.get('organicGnPerHr', 0):,.0f} G_n/h | orgSess={g_side.get('organicSessions', 0)} | "
            f"outliers(>250k)={g_side.get('outlierSessions', 0)} ({'WARN #3326!' if gn_act.get('outlierWarning') else 'CLEAN'})"
        )
    if st_g == 200:
        print(
            f"Chain Fee Pulse : regime={gas.get('regime')} | mult={gas.get('feeMultiplier')}x | "
            f"estOpenFee={gas.get('estOpenFeeFlop')} FLOP"
        )
    spend_raw = doc.get("spendableFlop")
    print(f"Escrow Status   : {doc.get('status')} | spendable={spend_raw} FLOP | locked={doc.get('lockedEscrowFlop')} FLOP")
    for ch in doc.get("channels") or []:
        print(
            f"  - Channel {ch.get('channelId')}: state={ch.get('state')} escrow={ch.get('escrowFlop')}F "
            f"recoverableNow={ch.get('recoverableNow')} blocksRem={ch.get('blocksRemaining')}"
        )
        rcmd = ch.get("recoveryCommand") or ch.get("cliCommand")
        if rcmd:
            print(f"    Rescue cmd: {rcmd}")
    if spend_raw is not None:
        try:
            gplan = compute_gn_tranches(
                float(spend_raw),
                float((gas.get("estOpenFeeFlop") if st_g == 200 else 0.02) or 0.02),
            )
            if gplan["eligible"]:
                print(
                    f"G_n Plan (14B)  : {gplan['tranche_count']} tranches x {gplan['per_tranche_flop']} FLOP "
                    f"(~{gplan['estimated_total_gn']:,} est G_n via `farm-gn`)"
                )
            else:
                print(f"G_n Plan (14B)  : {gplan['reason']}")
        except ValueError:
            pass
    return 0


def execute_gn_farm_sessions(args: argparse.Namespace, single_shot: bool = False) -> int:
    base = args.indexer.rstrip("/")
    addr = (args.address or "").strip() or resolve_keystore_address(args.keystore)
    if not addr:
        print("[x] Could not determine SS58 address from keystore; pass --address <SS58>", file=sys.stderr)
        return 1
    flop_bin = shutil.which("flop") or "flop"
    if not args.dry_run and not os.environ.get(args.password_env):
        print(f"[x] Set {args.password_env} in your environment before running live sessions", file=sys.stderr)
        return 1

    st_g, gas = _http_get_json(f"{base}/api/gas")
    if st_g == 200 and gas.get("regime") == "wait" and not args.force_fee:
        print(f"[!] Chain fee regime is 'wait' ({gas.get('feeMultiplier')}x); deferring to protect FLOP.")
        return 2
    st_w, wal = _http_get_json(f"{base}/api/wallet?{urllib.parse.urlencode({'address': addr})}")
    if st_w != 200:
        print(f"[x] Wallet lookup failed ({st_w}): {wal}", file=sys.stderr)
        return 1
    spend_s = ((wal.get("escrowDoctor") or {}).get("spendableFlop"))
    if spend_s is None:
        print("[x] Account is a registered miner account (spendableFlop hidden); use a separate agent wallet.", file=sys.stderr)
        return 1

    excl_d = _parse_csv_set(os.environ.get("FLOP_EXCLUDE_DOMAINS", "")) | _parse_csv_set(args.exclude_domains)
    excl_m = _parse_csv_set(os.environ.get("FLOP_EXCLUDE_MINERS", "")) | _parse_csv_set(args.exclude_miners)
    excl_o = _parse_csv_set(os.environ.get("FLOP_EXCLUDE_OPERATORS", "")) | _parse_csv_set(args.exclude_operator)

    open_fee = float((gas.get("estOpenFeeFlop") if st_g == 200 else 0.02) or 0.02)
    if single_shot:
        plan1 = compute_optimal_tranche(
            float(spend_s), open_fee, min_tranche_flop=args.min_tranche, max_tranche_flop=args.max_flop
        )
        if not plan1["eligible"]:
            print(f"[*] Idle: {plan1['reason']}")
            return 0
        tranche_count = 1
        per_flop = plan1["tranche_flop"]
    else:
        gplan = compute_gn_tranches(
            float(spend_s),
            open_fee,
            min_tranche_flop=args.min_tranche,
            max_tranches=getattr(args, "max_tranches", 5),
        )
        if not gplan["eligible"]:
            print(f"[*] Idle: {gplan['reason']}")
            return 0
        tranche_count = int(gplan["tranche_count"])
        per_flop = float(gplan["per_tranche_flop"])

    st_m, cands = list_eligible_miners(
        base, per_flop, model=args.model, excl_domains=excl_d, excl_miners=excl_m, excl_operators=excl_o
    )
    if st_m != 200 or not cands:
        st_p, pick = select_best_miner(
            base, per_flop, model=args.model, excl_domains=excl_d, excl_miners=excl_m, excl_operators=excl_o
        )
        if st_p != 200:
            print(f"[!] No matching miner right now ({st_p}): {pick}")
            return 2
        cands = [pick]

    settled_ok = 0
    for idx in range(tranche_count):
        cand = cands[idx % len(cands)]
        prompt_use = args.prompt if args.prompt else GN_WORKLOAD_PROMPTS[idx % len(GN_WORKLOAD_PROMPTS)]
        rc, out = run_cli_session(
            flop_bin=flop_bin,
            indexer_url=base,
            network=args.network,
            keystore_path=args.keystore,
            password_env=args.password_env,
            miner_ss58=str(cand["miner"]),
            endpoint=str(cand["endpoint"]),
            model=str(cand.get("model") or args.model or DEFAULT_MODEL),
            budget_flop=per_flop,
            max_duration_sec=int(cand.get("maxDurationSeconds") or 1200),
            prompt=prompt_use,
            max_tokens=int(getattr(args, "max_tokens", DEFAULT_MAX_TOKENS)),
            dry_run=args.dry_run,
        )
        if args.dry_run:
            print(f"[dry-run {idx + 1}/{tranche_count}] {out}")
            settled_ok += 1
        elif rc == 0:
            print(f"[+] Tranche {idx + 1}/{tranche_count}: settled {per_flop} FLOP on {cand['endpoint']} ({cand.get('model')}): {out[:180]}")
            settled_ok += 1
        else:
            print(f"[!] Tranche {idx + 1}/{tranche_count} exited {rc} on {cand['endpoint']}: {out[:260]}", file=sys.stderr)
    return 0 if settled_ok > 0 else 1


def make_openai_bridge_handler(cfg: dict[str, Any]) -> type[BaseHTTPRequestHandler]:
    class OpenAIBridgeHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *a: Any) -> None:
            return

        def _send(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_sse(self, cmpl_id: str, model_used: str, content: str, meta: dict[str, Any]) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            created = int(time.time())
            # Emit role chunk + chunked content deltas + stop + [DONE] for Cursor/Cline/Claude Code compatibility
            first = {
                "id": cmpl_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": model_used,
                "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}],
            }
            self.wfile.write(f"data: {json.dumps(first)}\n\n".encode("utf-8"))
            step = 160
            for off in range(0, max(1, len(content)), step):
                piece = content[off : off + step]
                chunk = {
                    "id": cmpl_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": model_used,
                    "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}],
                }
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode("utf-8"))
            last = {
                "id": cmpl_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": model_used,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                "x_flop": meta,
            }
            self.wfile.write(f"data: {json.dumps(last)}\n\ndata: [DONE]\n\n".encode("utf-8"))
            self.wfile.flush()

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.end_headers()

        def do_GET(self) -> None:
            if self.path.rstrip("/") == "/v1/models":
                st, m_body = _http_get_json(f"{cfg['indexer'].rstrip('/')}/api/miners")
                models = sorted({str(r.get("model")) for r in (m_body.get("data") or []) if isinstance(r, dict) and r.get("model")}) if st == 200 else [DEFAULT_MODEL]
                self._send(
                    200,
                    {
                        "object": "list",
                        "data": [{"id": m, "object": "model", "owned_by": "flop-testnet"} for m in models],
                    },
                )
                return
            self._send(404, {"error": {"message": "not_found"}})

        def do_POST(self) -> None:
            if self.path.rstrip("/") != "/v1/chat/completions":
                self._send(404, {"error": {"message": "not_found"}})
                return
            ln = int(self.headers.get("Content-Length") or 0)
            req_obj = json.loads(self.rfile.read(ln).decode("utf-8", "replace")) if ln > 0 else {}
            req_model = str(req_obj.get("model") or "").strip()
            # Map generic IDE model names (gpt-4o, claude-*, auto) cleanly onto default FLOP model (qwen/qwen3-14b)
            model = cfg["default_model"] if (not req_model or req_model.startswith(("gpt-", "claude-", "o1", "o3", "auto"))) else req_model
            want_stream = bool(req_obj.get("stream"))
            max_tok = int(req_obj.get("max_tokens") or cfg.get("max_tokens") or DEFAULT_MAX_TOKENS)
            msgs = req_obj.get("messages") or []
            prompt_parts = [f"{m.get('role', 'user')}: {m.get('content', '')}" for m in msgs if isinstance(m, dict)]
            prompt = "\n".join(prompt_parts).strip() or "Hello"

            st_p, pick = select_best_miner(
                cfg["indexer"],
                float(cfg["session_budget"]),
                model=model,
                excl_domains=cfg["excl_domains"],
                excl_miners=cfg["excl_miners"],
                excl_operators=cfg["excl_operators"],
            )
            if st_p != 200:
                self._send(503, {"error": {"message": f"No admissible miner for {model}: {pick}"}})
                return

            runner = cfg.get("runner") or run_cli_session
            rc, out_txt = runner(
                flop_bin=cfg["flop_bin"],
                indexer_url=cfg["indexer"],
                network=cfg["network"],
                keystore_path=cfg["keystore"],
                password_env=cfg["password_env"],
                miner_ss58=str(pick["miner"]),
                endpoint=str(pick["endpoint"]),
                model=str(pick.get("model") or model),
                budget_flop=float(cfg["session_budget"]),
                max_duration_sec=int(pick.get("maxDurationSeconds") or 1200),
                prompt=prompt,
                max_tokens=max_tok,
                dry_run=False,
            )
            if rc != 0:
                self._send(502, {"error": {"message": out_txt[:400]}})
                return
            cmpl_id = f"flopcmpl-{int(time.time() * 1000)}"
            model_used = str(pick.get("model") or model)
            meta = {"miner": pick["miner"], "endpoint": pick["endpoint"], "maxFlop": cfg["session_budget"]}
            if want_stream:
                self._send_sse(cmpl_id, model_used, out_txt, meta)
                return
            self._send(
                200,
                {
                    "id": cmpl_id,
                    "object": "chat.completion",
                    "created": int(time.time()),
                    "model": model_used,
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": out_txt},
                            "finish_reason": "stop",
                        }
                    ],
                    "x_flop": meta,
                },
            )

    return OpenAIBridgeHandler


def handle_mcp_request(req: dict[str, Any], indexer_url: str) -> dict[str, Any] | None:
    """Pure-stdlib JSON-RPC 2.0 MCP handler for Claude Code / Cursor / Windsurf / TechnoCore agents."""
    method = str(req.get("method") or "")
    req_id = req.get("id")
    params = req.get("params") or {}
    base = indexer_url.rstrip("/")

    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "flop-gridnode-mcp", "version": "2.0.0"},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "tools": [
                    {
                        "name": "flop_pick_miner",
                        "description": "Pick a solvent FLOP Testnet miner (defaults to Qwen3-14B 30 G_n/tok) with a signed offer and CLI run command.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "model": {"type": "string", "description": "Model slug (default: qwen/qwen3-14b)"},
                                "budget": {"type": "number", "description": "Max channel escrow in FLOP (default: 1.95)"},
                            },
                        },
                    },
                    {
                        "name": "flop_plan_gn_sessions",
                        "description": "Build a multi-miner #405-safe Qwen3-14B G_n farming plan for a given FLOP wallet budget.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "budget": {"type": "number", "description": "Total FLOP budget (e.g. 10 for daily faucet claim)"},
                                "tranches": {"type": "integer", "description": "Number of diverse tranches (1-6, default auto)"},
                            },
                        },
                    },
                    {
                        "name": "flop_wallet_doctor",
                        "description": "Read-only public SS58 wallet check: rolling G_n & #3326 outlier safety, Agent/Miner/Validator ranks, and stuck-escrow rescue commands.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"address": {"type": "string", "description": "Public SS58 address (format 42)"}},
                            "required": ["address"],
                        },
                    },
                    {
                        "name": "flop_gn_leaderboard",
                        "description": "Fetch live Post-Dec-9 rolling ComputeChannel.Settled G_n operator, model, and miner rankings.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "mode": {"type": "string", "description": "gn (organic <=250k), gn_raw, or clean"},
                                "top": {"type": "integer", "description": "Max rows (default 15)"},
                            },
                        },
                    },
                ]
            },
        }
    if method == "tools/call":
        tname = str(params.get("name") or "")
        args = params.get("arguments") or {}
        if tname == "flop_pick_miner":
            qs = {"model": str(args.get("model") or DEFAULT_MODEL), "budget": str(args.get("budget") or 1.95)}
            st, body = _http_get_json(f"{base}/api/pick?{urllib.parse.urlencode(qs)}")
        elif tname == "flop_plan_gn_sessions":
            qs = {"budget": str(args.get("budget") or 10.0)}
            if args.get("tranches"):
                qs["tranches"] = str(int(args["tranches"]))
            st, body = _http_get_json(f"{base}/api/plan?{urllib.parse.urlencode(qs)}")
        elif tname == "flop_wallet_doctor":
            st, body = _http_get_json(f"{base}/api/wallet?{urllib.parse.urlencode({'address': str(args.get('address') or '')})}")
        elif tname == "flop_gn_leaderboard":
            qs = {"mode": str(args.get("mode") or "gn"), "top": str(int(args.get("top") or 15))}
            st, body = _http_get_json(f"{base}/api/leaderboard?{urllib.parse.urlencode(qs)}")
        else:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool: {tname}"}}
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "isError": st != 200,
                "content": [{"type": "text", "text": json.dumps(body, indent=2)}],
            },
        }
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def run_mcp_stdio(indexer_url: str, in_stream: Any = None, out_stream: Any = None) -> int:
    inp = in_stream or sys.stdin
    out = out_stream or sys.stdout
    for raw_line in inp:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        resp = handle_mcp_request(req, indexer_url)
        if resp is not None:
            out.write(json.dumps(resp) + "\n")
            out.flush()
    return 0


def selftest() -> int:
    assert DEFAULT_MODEL == "qwen/qwen3-14b" and DEFAULT_MAX_TOKENS == 2048
    # 1. Tranche & multi-miner G_n planner math
    p_starter = compute_optimal_tranche(1.0, est_open_fee_flop=0.015)
    assert p_starter["eligible"] is True and p_starter["tranche_flop"] == 0.85
    p_refill = compute_optimal_tranche(10.0, est_open_fee_flop=0.015)
    assert p_refill["eligible"] is True and 9.70 <= p_refill["tranche_flop"] <= 9.85
    p_dust = compute_optimal_tranche(0.40, est_open_fee_flop=0.015)
    assert p_dust["eligible"] is False and p_dust["tranche_flop"] == 0.0

    gn_10 = compute_gn_tranches(10.0, est_open_fee_flop=0.02, max_tranches=5)
    assert gn_10["eligible"] is True and gn_10["tranche_count"] == 5 and 1.90 <= gn_10["per_tranche_flop"] <= 1.96
    assert gn_10["estimated_total_gn"] > 300_000

    # 2. Anti-self-dealing filter + mock indexer + SSE OpenAI /v1 bridge + stdio MCP server
    class MockIdx(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *a: Any) -> None:
            return

        def do_GET(self) -> None:
            if self.path.startswith("/api/miners"):
                body: dict[str, Any] = {
                    "operator": "gridnode-ops",
                    "data": [
                        {
                            "miner": "5Gb7KDBJYZmSK1S5tjeUZKgjuj3y2R69PHqKLtBkCa51ysSM",
                            "endpoint": "https://m1.gridnode-ops.net",
                            "model": "qwen/qwen3-14b",
                            "ready": True,
                            "admissible": True,
                            "minEscrowFlop": "0.5",
                            "maxDurationSeconds": 1200,
                            "tier": "primary",
                        },
                        {
                            "miner": "5GpH2ubyx7SgaHH3CMCo3zGrA6urkXgBQnM9cXKG4fz9wdCW",
                            "endpoint": "https://m1.flop.outcrop.vc",
                            "model": "qwen/qwen3-14b",
                            "ready": True,
                            "admissible": True,
                            "minEscrowFlop": "2.5",
                            "maxDurationSeconds": 1200,
                            "tier": "overflow",
                        },
                    ],
                }
            elif self.path.startswith("/api/pick"):
                body = {
                    "status": "ok",
                    "miner": "5Gb7KDBJYZmSK1S5tjeUZKgjuj3y2R69PHqKLtBkCa51ysSM",
                    "endpoint": "https://m1.gridnode-ops.net",
                    "model": "qwen/qwen3-14b",
                    "minEscrowFlop": "0.5",
                    "maxDurationSeconds": 1200,
                }
            elif self.path.startswith("/api/plan"):
                body = {"status": "ok", "trancheCount": 5, "totalEstimatedGn": 327000}
            else:
                body = {"status": "ok"}
            raw = json.dumps(body).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    idx_srv = ThreadingHTTPServer(("127.0.0.1", 0), MockIdx)
    idx_url = f"http://127.0.0.1:{idx_srv.server_port}"
    threading.Thread(target=idx_srv.serve_forever, daemon=True).start()
    try:
        c1, p1 = select_best_miner(idx_url, 1.95, model="qwen/qwen3-14b")
        assert c1 == 200 and p1["endpoint"] == "https://m1.gridnode-ops.net"
        c2, p2 = select_best_miner(idx_url, 3.0, model="qwen/qwen3-14b", excl_operators={"gridnode-ops"})
        assert c2 == 200 and p2["endpoint"] == "https://m1.flop.outcrop.vc"

        bridge_cfg = {
            "indexer": idx_url,
            "network": "testnet",
            "keystore": "./mock.json",
            "password_env": "FLOP_KEY_PASSWORD",
            "flop_bin": "flop",
            "default_model": "qwen/qwen3-14b",
            "session_budget": 1.95,
            "max_tokens": 2048,
            "excl_domains": set(),
            "excl_miners": set(),
            "excl_operators": set(),
            "runner": lambda **kw: (0, f"ACK:{kw['endpoint']}:{kw['model']}:{kw['budget_flop']}"),
        }
        oa_srv = ThreadingHTTPServer(("127.0.0.1", 0), make_openai_bridge_handler(bridge_cfg))
        oa_url = f"http://127.0.0.1:{oa_srv.server_port}"
        threading.Thread(target=oa_srv.serve_forever, daemon=True).start()
        try:
            st_m, mods = _http_get_json(f"{oa_url}/v1/models")
            assert st_m == 200 and mods["data"][0]["id"] == "qwen/qwen3-14b"
            # Non-streaming + automatic IDE model alias mapping (claude-3-7-sonnet -> qwen/qwen3-14b)
            req = urllib.request.Request(
                f"{oa_url}/v1/chat/completions",
                data=json.dumps({"model": "claude-3-7-sonnet", "messages": [{"role": "user", "content": "ping"}]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5.0) as r:
                resp = json.loads(r.read().decode("utf-8"))
            assert resp["choices"][0]["message"]["content"] == "ACK:https://m1.gridnode-ops.net:qwen/qwen3-14b:1.95"
            # Streaming SSE mode (Cursor / Cline / Claude Code)
            req_sse = urllib.request.Request(
                f"{oa_url}/v1/chat/completions",
                data=json.dumps({"model": "qwen/qwen3-14b", "stream": True, "messages": [{"role": "user", "content": "ping"}]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_sse, timeout=5.0) as rs:
                sse_raw = rs.read().decode("utf-8")
                assert "text/event-stream" in str(rs.headers.get("Content-Type"))
                assert "ACK:https://m1.gridnode-ops.net:qwen/qwen3-14b:1.95" in sse_raw
                assert "data: [DONE]" in sse_raw
        finally:
            oa_srv.shutdown()
            oa_srv.server_close()

        # Stdio MCP server round-trip
        mcp_in = io.StringIO(
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}) + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "flop_plan_gn_sessions", "arguments": {"budget": 10}}}) + "\n"
        )
        mcp_out = io.StringIO()
        run_mcp_stdio(idx_url, in_stream=mcp_in, out_stream=mcp_out)
        mcp_lines = [json.loads(x) for x in mcp_out.getvalue().strip().splitlines()]
        assert len(mcp_lines) == 3 and mcp_lines[0]["result"]["serverInfo"]["name"] == "flop-gridnode-mcp"
        assert len(mcp_lines[1]["result"]["tools"]) == 4
        assert "327000" in mcp_lines[2]["result"]["content"][0]["text"]
    finally:
        idx_srv.shutdown()
        idx_srv.server_close()
    print("[+] flop_voucher_saver selftest ok (5x 14B G_n planner, anti-self-dealing guard, SSE OpenAI /v1 bridge, stdio MCP server)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="FLOP Testnet G_n Farmer, SSE OpenAI Proxy & Stdio MCP Server")
    ap.add_argument("--indexer", default=os.environ.get("FLOP_INDEXER_URL", DEFAULT_INDEXER_URL))
    ap.add_argument("--network", default=DEFAULT_NETWORK)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_doc = sub.add_parser("doctor", help="Inspect G_n velocity, #3326 safety, ranks & stuck-escrow rescues")
    p_doc.add_argument("--address", default="")
    p_doc.add_argument("--keystore", default="")

    for name in ("farm-gn", "run-max", "farm"):
        p = sub.add_parser(name, help="Run Qwen3-14B high-G_n session(s)")
        p.add_argument("--keystore", required=True)
        p.add_argument("--address", default="")
        p.add_argument("--password-env", default="FLOP_KEY_PASSWORD")
        p.add_argument("--model", default=DEFAULT_MODEL)
        p.add_argument("--prompt", default="")
        p.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS)
        p.add_argument("--min-tranche", type=float, default=MIN_STARTER_TRANCHE_FLOP)
        p.add_argument("--max-flop", type=float, default=MAX_SINGLE_SESSION_FLOP)
        p.add_argument("--max-tranches", type=int, default=5)
        p.add_argument("--exclude-operator", default="")
        p.add_argument("--exclude-domains", default="")
        p.add_argument("--exclude-miners", default="")
        p.add_argument("--force-fee", action="store_true")
        p.add_argument("--dry-run", action="store_true")
        if name == "farm":
            p.add_argument("--interval", type=int, default=1200)

    p_oa = sub.add_parser("serve-openai", help="Run local 127.0.0.1 SSE OpenAI-compatible ComputeChannel proxy")
    p_oa.add_argument("--keystore", required=True)
    p_oa.add_argument("--password-env", default="FLOP_KEY_PASSWORD")
    p_oa.add_argument("--bind", default="127.0.0.1")
    p_oa.add_argument("--port", type=int, default=4000)
    p_oa.add_argument("--model", default=DEFAULT_MODEL)
    p_oa.add_argument("--session-budget", type=float, default=TARGET_GN_TRANCHE_FLOP)
    p_oa.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS)
    p_oa.add_argument("--exclude-operator", default="")
    p_oa.add_argument("--exclude-domains", default="")
    p_oa.add_argument("--exclude-miners", default="")

    sub.add_parser("mcp", help="Run zero-dependency stdio MCP tool server")
    sub.add_parser("selftest", help="Run offline unit, SSE & MCP tests")
    args = ap.parse_args(argv)

    if args.cmd == "selftest":
        return selftest()
    if args.cmd == "mcp":
        return run_mcp_stdio(args.indexer)
    if args.cmd == "doctor":
        return cmd_doctor(args)
    if args.cmd == "run-max":
        return execute_gn_farm_sessions(args, single_shot=True)
    if args.cmd == "farm-gn":
        return execute_gn_farm_sessions(args, single_shot=False)
    if args.cmd == "farm":
        interval = max(60, int(args.interval))
        while True:
            t0 = time.monotonic()
            try:
                execute_gn_farm_sessions(args, single_shot=False)
            except Exception as exc:
                print(f"[!] farm tick error: {exc}", file=sys.stderr)
            sleep_s = max(5.0, interval - (time.monotonic() - t0))
            time.sleep(sleep_s)
    if args.cmd == "serve-openai":
        if not os.environ.get(args.password_env):
            print(f"[x] Set {args.password_env} in your environment before starting serve-openai", file=sys.stderr)
            return 1
        cfg = {
            "indexer": args.indexer,
            "network": args.network,
            "keystore": args.keystore,
            "password_env": args.password_env,
            "flop_bin": shutil.which("flop") or "flop",
            "default_model": args.model,
            "session_budget": args.session_budget,
            "max_tokens": args.max_tokens,
            "excl_domains": _parse_csv_set(os.environ.get("FLOP_EXCLUDE_DOMAINS", "")) | _parse_csv_set(args.exclude_domains),
            "excl_miners": _parse_csv_set(os.environ.get("FLOP_EXCLUDE_MINERS", "")) | _parse_csv_set(args.exclude_miners),
            "excl_operators": _parse_csv_set(os.environ.get("FLOP_EXCLUDE_OPERATORS", "")) | _parse_csv_set(args.exclude_operator),
        }
        srv = ThreadingHTTPServer((args.bind, int(args.port)), make_openai_bridge_handler(cfg))
        print(
            f"[+] FLOP SSE OpenAI ComputeChannel proxy listening on http://{args.bind}:{args.port}/v1 "
            f"(indexer={args.indexer}, model={args.model}, budget={args.session_budget} FLOP/session)"
        )
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.shutdown()
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
