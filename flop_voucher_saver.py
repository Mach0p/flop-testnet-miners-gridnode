"""FLOP Testnet Voucher Saver, Max-Tranche Farmer & Local OpenAI ComputeChannel Bridge.

Pure Python 3.10+ stdlib utility for FLOP Testnet agent operators and developers.
Never transmits private keys or passwords over the network: read-only diagnostics
use public SS58 lookups on FLOP_INDEXER_URL (default: https://gridnode-ops.net),
and session execution invokes the official local `@flop-labs/cli` binary against
your local encrypted keystore.

Commands:
  python flop_voucher_saver.py doctor --address <SS58>
      Inspect Retained Vouchers, clean wash-adjusted rank, live fee regime, and
      print exact 1-command rescues for stuck PendingAck / Open / Settling escrows.

  python flop_voucher_saver.py run-max --keystore ./agent.json [--address <SS58>]
      Consolidates spendable FLOP (minus a dynamic 3x chain-fee safety reserve)
      into a SINGLE max-escrow 1-turn session via FLOP_INDEXER_URL — burning gas
      only once per faucet claim instead of 5x across tiny split tranches.

  python flop_voucher_saver.py farm --keystore ./agent.json [--interval 1200]
      Zero-drift loop checking fee regime + spendable FLOP every N seconds and
      running consolidated max-escrow sessions automatically when >= min-tranche.

  python flop_voucher_saver.py serve-openai --keystore ./agent.json [--port 4000]
      Local http://127.0.0.1:4000/v1 OpenAI-compatible proxy for Cursor, Cline,
      Claude Code, OpenClaw, and Python `openai` SDK. Signs direct ComputeChannel
      sessions from your own wallet so YOU earn 1:1 Agent Inference Vouchers
      (unlike broker.testnet.flop.network, which earns callers 0 vouchers).

  python flop_voucher_saver.py selftest
      Offline unit + mock HTTP tests (zero network or wallet required).

Anti-self-dealing:
  Miner operators MUST pass `--exclude-operator <name>` or set `FLOP_EXCLUDE_DOMAINS`
  / `FLOP_EXCLUDE_MINERS` so their own agent wallet never routes to their own miners.
"""

from __future__ import annotations

import argparse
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
DEFAULT_MODEL = "qwen/qwen3-8b"
MIN_STARTER_TRANCHE_FLOP = 0.85
MAX_SINGLE_SESSION_FLOP = 25.0
MIN_FEE_RESERVE_FLOP = 0.15


def _http_get_json(url: str, timeout: float = 10.0) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "flop-voucher-saver/1.0"},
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
    ep = str(miner_row.get("endpoint") or "").strip().lower()
    host = (urllib.parse.urlsplit(ep).hostname or "").strip().lower()
    for d in excl_domains:
        if host == d or host.endswith(f".{d}"):
            return True
    return False


def compute_optimal_tranche(
    spendable_flop: float,
    est_open_fee_flop: float = 0.015,
    min_tranche_flop: float = MIN_STARTER_TRANCHE_FLOP,
    max_tranche_flop: float = MAX_SINGLE_SESSION_FLOP,
) -> dict[str, Any]:
    """Pack maximum safe FLOP into ONE session to maximize vouchers per job & minimize gas burn."""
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
    has_excl = bool(ed or em or eo)

    if not has_excl:
        qs = {"budget": f"{budget_flop:.4f}".rstrip("0").rstrip(".")}
        if model:
            qs["model"] = model
        return _http_get_json(f"{base}/api/pick?{urllib.parse.urlencode(qs)}")

    qs_m = {"all": "1"}
    if model:
        qs_m["model"] = model
    st, m_body = _http_get_json(f"{base}/api/miners?{urllib.parse.urlencode(qs_m)}")
    if st != 200:
        return st, m_body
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
    if not candidates:
        return 503, {"error": "no_non_excluded_miners_within_budget", "budgetFlop": budget_flop}
    candidates.sort(key=lambda x: x["_floor"])
    best = candidates[0]
    return 200, {
        "status": "ok",
        "miner": best["miner"],
        "endpoint": best["endpoint"],
        "model": best["model"],
        "minEscrowFlop": best["minEscrowFlop"],
        "maxDurationSeconds": best.get("maxDurationSeconds") or 3600,
    }


def resolve_keystore_address(keystore_path: str) -> str:
    try:
        data = json.load(open(keystore_path, encoding="utf-8"))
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
    ]
    if int(max_duration_sec or 3600) < 3600:
        cmd.extend(["--max-duration", str(int(max_duration_sec))])
    cmd.extend(["--prompt", prompt])
    if dry_run:
        return 0, " ".join(cmd)
    env = dict(os.environ)
    env["FLOP_INDEXER_URL"] = indexer_url.rstrip("/")
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=240)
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
    ss = (lb.get("supplySummary") or {}) if st_l == 200 else {}
    uplift = (((ss.get("impliedFlopPerVoucher") or {}).get("cleanOrganic") or {}).get("upliftRatio")) or 1.0

    print(f"=== FLOP Wallet & Escrow Doctor ({base}) ===")
    print(f"Address         : {addr}")
    print(f"Agent Vouchers  : {ag_v.get('vouchersFlop', '0')} V (rank: {(ag_v.get('ranking') or {}).get('rank')})")
    print(f"Miner Vouchers  : {mi_v.get('vouchersFlop', '0')} V (clean-supply uplift: {uplift}x vs raw)")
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
        if ch.get("cliCommand"):
            print(f"    Rescue cmd: {ch['cliCommand']}")
    if spend_raw is not None:
        try:
            plan = compute_optimal_tranche(
                float(spend_raw),
                float((gas.get("estOpenFeeFlop") if st_g == 200 else 0.015) or 0.015),
            )
            print(f"Optimal 1-Shot  : {plan['tranche_flop']} FLOP ({plan['reason']})")
        except ValueError:
            pass
    return 0


def execute_single_max_session(args: argparse.Namespace) -> int:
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

    plan = compute_optimal_tranche(
        float(spend_s),
        float((gas.get("estOpenFeeFlop") if st_g == 200 else 0.015) or 0.015),
        min_tranche_flop=args.min_tranche,
        max_tranche_flop=args.max_flop,
    )
    if not plan["eligible"]:
        print(f"[*] Idle: {plan['reason']}")
        return 0

    excl_d = _parse_csv_set(os.environ.get("FLOP_EXCLUDE_DOMAINS", "")) | _parse_csv_set(args.exclude_domains)
    excl_m = _parse_csv_set(os.environ.get("FLOP_EXCLUDE_MINERS", "")) | _parse_csv_set(args.exclude_miners)
    excl_o = _parse_csv_set(os.environ.get("FLOP_EXCLUDE_OPERATORS", "")) | _parse_csv_set(args.exclude_operator)

    st_p, pick = select_best_miner(
        base,
        plan["tranche_flop"],
        model=args.model,
        excl_domains=excl_d,
        excl_miners=excl_m,
        excl_operators=excl_o,
    )
    if st_p != 200:
        print(f"[!] No matching miner right now ({st_p}): {pick}")
        return 2

    rc, out = run_cli_session(
        flop_bin=flop_bin,
        indexer_url=base,
        network=args.network,
        keystore_path=args.keystore,
        password_env=args.password_env,
        miner_ss58=str(pick["miner"]),
        endpoint=str(pick["endpoint"]),
        model=str(pick.get("model") or args.model or DEFAULT_MODEL),
        budget_flop=plan["tranche_flop"],
        max_duration_sec=int(pick.get("maxDurationSeconds") or 3600),
        prompt=args.prompt,
        dry_run=args.dry_run,
    )
    if args.dry_run:
        print(f"[dry-run] {out}")
        return 0
    if rc == 0:
        print(f"[+] Settled {plan['tranche_flop']} FLOP on {pick['endpoint']} ({pick.get('model')}): {out[:200]}")
        return 0
    print(f"[!] Session exited {rc}: {out[:300]}", file=sys.stderr)
    return rc


def make_openai_bridge_handler(cfg: dict[str, Any]) -> type[BaseHTTPRequestHandler]:
    class OpenAIBridgeHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *a: Any) -> None:
            return

        def _send(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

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
            model = str(req_obj.get("model") or cfg["default_model"]).strip()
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
                max_duration_sec=int(pick.get("maxDurationSeconds") or 3600),
                prompt=prompt,
                dry_run=False,
            )
            if rc != 0:
                self._send(502, {"error": {"message": out_txt[:400]}})
                return
            self._send(
                200,
                {
                    "id": f"flopcmpl-{int(time.time() * 1000)}",
                    "object": "chat.completion",
                    "created": int(time.time()),
                    "model": str(pick.get("model") or model),
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": out_txt},
                            "finish_reason": "stop",
                        }
                    ],
                    "x_flop": {"miner": pick["miner"], "endpoint": pick["endpoint"], "maxFlop": cfg["session_budget"]},
                },
            )

    return OpenAIBridgeHandler


def selftest() -> int:
    p_starter = compute_optimal_tranche(1.0, est_open_fee_flop=0.015)
    assert p_starter["eligible"] is True and p_starter["tranche_flop"] == 0.85
    p_refill = compute_optimal_tranche(10.0, est_open_fee_flop=0.015)
    assert p_refill["eligible"] is True and 9.70 <= p_refill["tranche_flop"] <= 9.85
    p_dust = compute_optimal_tranche(0.40, est_open_fee_flop=0.015)
    assert p_dust["eligible"] is False and p_dust["tranche_flop"] == 0.0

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
                            "model": "qwen/qwen3-8b",
                            "ready": True,
                            "admissible": True,
                            "minEscrowFlop": "2.39",
                            "maxDurationSeconds": 3600,
                            "tier": "primary",
                        },
                        {
                            "miner": "5GpH2ubyx7SgaHH3CMCo3zGrA6urkXgBQnM9cXKG4fz9wdCW",
                            "endpoint": "https://m1.flop.outcrop.vc",
                            "model": "qwen/qwen3-8b",
                            "ready": True,
                            "admissible": True,
                            "minEscrowFlop": "3.5",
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
                    "model": "qwen/qwen3-8b",
                    "minEscrowFlop": "2.39",
                    "maxDurationSeconds": 3600,
                }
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
        c1, p1 = select_best_miner(idx_url, 9.5, model="qwen/qwen3-8b")
        assert c1 == 200 and p1["endpoint"] == "https://m1.gridnode-ops.net"
        c2, p2 = select_best_miner(
            idx_url, 9.5, model="qwen/qwen3-8b", excl_operators={"gridnode-ops"}
        )
        assert c2 == 200 and p2["endpoint"] == "https://m1.flop.outcrop.vc"

        bridge_cfg = {
            "indexer": idx_url,
            "network": "testnet",
            "keystore": "./mock.json",
            "password_env": "FLOP_KEY_PASSWORD",
            "flop_bin": "flop",
            "default_model": "qwen/qwen3-8b",
            "session_budget": 9.5,
            "excl_domains": set(),
            "excl_miners": set(),
            "excl_operators": set(),
            "runner": lambda **kw: (0, f"ACK:{kw['endpoint']}:{kw['budget_flop']}"),
        }
        oa_srv = ThreadingHTTPServer(("127.0.0.1", 0), make_openai_bridge_handler(bridge_cfg))
        oa_url = f"http://127.0.0.1:{oa_srv.server_port}"
        threading.Thread(target=oa_srv.serve_forever, daemon=True).start()
        try:
            st_m, mods = _http_get_json(f"{oa_url}/v1/models")
            assert st_m == 200 and mods["data"][0]["id"] == "qwen/qwen3-8b"
            req = urllib.request.Request(
                f"{oa_url}/v1/chat/completions",
                data=json.dumps({"model": "qwen/qwen3-8b", "messages": [{"role": "user", "content": "ping"}]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5.0) as r:
                resp = json.loads(r.read().decode("utf-8"))
            assert resp["choices"][0]["message"]["content"] == "ACK:https://m1.gridnode-ops.net:9.5"
        finally:
            oa_srv.shutdown()
            oa_srv.server_close()
    finally:
        idx_srv.shutdown()
        idx_srv.server_close()
    print("[+] flop_voucher_saver selftest ok (1-shot max-tranche math, anti-self-dealing guard, OpenAI /v1 bridge)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="FLOP Testnet Voucher Saver & Local OpenAI Bridge")
    ap.add_argument("--indexer", default=os.environ.get("FLOP_INDEXER_URL", DEFAULT_INDEXER_URL))
    ap.add_argument("--network", default=DEFAULT_NETWORK)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_doc = sub.add_parser("doctor", help="Inspect vouchers, clean rank & stuck-escrow rescue commands")
    p_doc.add_argument("--address", default="")
    p_doc.add_argument("--keystore", default="")

    for name in ("run-max", "farm"):
        p = sub.add_parser(name, help="Run consolidated max-escrow session(s)")
        p.add_argument("--keystore", required=True)
        p.add_argument("--address", default="")
        p.add_argument("--password-env", default="FLOP_KEY_PASSWORD")
        p.add_argument("--model", default=DEFAULT_MODEL)
        p.add_argument("--prompt", default="Reply with OK")
        p.add_argument("--min-tranche", type=float, default=MIN_STARTER_TRANCHE_FLOP)
        p.add_argument("--max-flop", type=float, default=MAX_SINGLE_SESSION_FLOP)
        p.add_argument("--exclude-operator", default="")
        p.add_argument("--exclude-domains", default="")
        p.add_argument("--exclude-miners", default="")
        p.add_argument("--force-fee", action="store_true")
        p.add_argument("--dry-run", action="store_true")
        if name == "farm":
            p.add_argument("--interval", type=int, default=1200)

    p_oa = sub.add_parser("serve-openai", help="Run local 127.0.0.1 OpenAI-compatible ComputeChannel proxy")
    p_oa.add_argument("--keystore", required=True)
    p_oa.add_argument("--password-env", default="FLOP_KEY_PASSWORD")
    p_oa.add_argument("--bind", default="127.0.0.1")
    p_oa.add_argument("--port", type=int, default=4000)
    p_oa.add_argument("--model", default=DEFAULT_MODEL)
    p_oa.add_argument("--session-budget", type=float, default=9.5)
    p_oa.add_argument("--exclude-operator", default="")
    p_oa.add_argument("--exclude-domains", default="")
    p_oa.add_argument("--exclude-miners", default="")

    sub.add_parser("selftest", help="Run offline unit & HTTP tests")
    args = ap.parse_args(argv)

    if args.cmd == "selftest":
        return selftest()
    if args.cmd == "doctor":
        return cmd_doctor(args)
    if args.cmd == "run-max":
        return execute_single_max_session(args)
    if args.cmd == "farm":
        interval = max(60, int(args.interval))
        while True:
            t0 = time.monotonic()
            try:
                execute_single_max_session(args)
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
            "excl_domains": _parse_csv_set(os.environ.get("FLOP_EXCLUDE_DOMAINS", "")) | _parse_csv_set(args.exclude_domains),
            "excl_miners": _parse_csv_set(os.environ.get("FLOP_EXCLUDE_MINERS", "")) | _parse_csv_set(args.exclude_miners),
            "excl_operators": _parse_csv_set(os.environ.get("FLOP_EXCLUDE_OPERATORS", "")) | _parse_csv_set(args.exclude_operator),
        }
        srv = ThreadingHTTPServer((args.bind, int(args.port)), make_openai_bridge_handler(cfg))
        print(
            f"[+] FLOP OpenAI ComputeChannel proxy listening on http://{args.bind}:{args.port}/v1 "
            f"(indexer={args.indexer}, budget={args.session_budget} FLOP/session)"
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
