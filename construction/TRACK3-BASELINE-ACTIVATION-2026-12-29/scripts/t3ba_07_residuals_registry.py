"""T3BA-07: residuals (R-T3-02/04/05B), authoritative acceptance status registry, query CLI, portable kit."""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

from common import (
    CLAIM, ROOT, T3V1, T3V11, read_json, read_tsv, sha256_file,
    ts_utc, with_digest, write_json, write_text, write_tsv,
)

OUT = ROOT / "evidence" / "residuals"
ACC = ROOT / "evidence" / "acceptance"
T3_BASE = T3V11 / "baseline-v1.1"
SOURCE_ARCHIVE = T3V1 / "source-archive"
PACK_DIGEST = "sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89"


def build_residuals() -> dict:
    manifest = read_json(T3_BASE / "BASELINE-MANIFEST.json")
    prov = read_json(ROOT / "evidence" / "governance" / "provenance-upgrade" / "CHANNEL.json")
    blind = read_json(ROOT / "evidence" / "blind-consumer" / "score-summary-v2.json")
    now = ts_utc()
    entries = [
        {
            "residual_id": "R-T3-02", "level": "L", "status": "PROPOSED_OPEN_UNKNOWN_INVESTIGATED",
            "impact_ceiling": "per-module token cost is UNKNOWN; native goal aggregate telemetry is not a per-module meter; wall clock and work units recorded; no shrinkage or stop",
            "event_and_deadline": "before any token-level cost claim or hard token budget gate ; 2027-01-31T23:59:59+08:00",
            "owner_ticket": "T3-V11-COST-01 / T3BA-COST-01",
            "compensation": "wall clock + work units + native goal aggregate telemetry snapshot; per-module/API-equivalent cost remains UNKNOWN; real spend 0",
            "owner": "Track3 cost owner",
            "evidence_ref": str(OUT / "R-T3-02-investigation.json"),
            "reopen_condition": "deadline reached, cost instrument becomes available, or token-level cost claim requested",
        },
        {
            "residual_id": "R-T3-04", "level": "M", "status": "PROPOSED_OPEN_CHANNEL_AND_FIRST_BATCH",
            "impact_ceiling": "172,411 PROVENANCE_ONLY concepts not individually human-reviewed and excluded from normative spec; upgrade channel exists but first batch has 0 normative promotions",
            "event_and_deadline": "before any PROVENANCE_ONLY concept is promoted to normative spec ; 2027-03-28T23:59:59+08:00",
            "owner_ticket": "T3-V11-QUAL-01 / T3BA-QUAL-01",
            "compensation": "full ID mapping + upgrade channel + first batch 24 with source anchor checks; 10 semantic-pending / 7 quality-hold / 7 quality-reject; no baseline mutation",
            "owner": "Track3 governance / quality owner",
            "evidence_ref": str(OUT / "R-T3-04-bridge.json"),
            "reopen_condition": "deadline reached or any provenance-only concept proposed for normative use",
        },
        {
            "residual_id": "R-T3-05B", "level": "M", "status": "PROPOSED_OPEN_OFFDISK_PACK_READY_NO_AUTH",
            "impact_ceiling": "5,985 files / 933 dirs / 757,694,770 bytes source mine have no off-disk second copy; single-disk loss risk",
            "event_and_deadline": "Owner provides authorized off-disk target OR before single-disk failure/migration ; 2027-03-28T23:59:59+08:00",
            "owner_ticket": "T3-V11-SEAL-OFFDISK-01 / T3BA-SEAL-OFFDISK-01",
            "compensation": "moveable seal kit (manifests + verifier + instructions) + off-disk request pack built; source ACL + 5,985 hashes/tree digest; off_disk_copy_completed=false",
            "owner": "Owner / storage owner",
            "evidence_ref": str(OUT / "R-T3-05B-offdisk-request-pack.json"),
            "reopen_condition": "Owner supplies authorized off-disk target or disk migration initiated",
        },
        {
            "residual_id": "R-T3BA-01", "level": "M", "status": "OPEN_GOVERNANCE_CANDIDATE",
            "impact_ceiling": "Track1 false-negative batch2 evidence is tautological self-confirmation and cannot support a 0% false-negative claim; independent sensitivity retest finds misses when normative wording lacks narrow trigger regex/case variants",
            "event_and_deadline": "before claiming Track3 activation false-negative recall or closing Card18 Gate5 ; 2027-01-31T23:59:59+08:00",
            "owner_ticket": "T3BA-GOV-01",
            "compensation": "downgraded record + independent sensitivity retest + governance candidate GOVT3BA-REPAIR-FN-01",
            "owner": "Track3 governance / Track1 checker owner",
            "evidence_ref": str(ROOT / "evidence" / "activation-reconcile" / "false-negative-deep-review.json"),
            "reopen_condition": "Track3 governance batch or repaired checker evidence",
        },
        {
            "residual_id": "R-T3BA-02", "level": "M", "status": "OPEN_GOVERNANCE_CANDIDATE",
            "impact_ceiling": "Track1 conflict-round2 218/218 resolved=true uses 2 generic templates; 155/218 are Cartesian pairs from one line; no substantive per-pair adjudication",
            "event_and_deadline": "before claiming 218 conflict-round2 candidates substantively adjudicated ; 2027-01-31T23:59:59+08:00",
            "owner_ticket": "T3BA-GOV-02",
            "compensation": "downgrade + independent 30-sample review (0 conflicts) + governance candidate GOVT3BA-REPAIR-CF2-01",
            "owner": "Track3 governance / Track1 checker owner",
            "evidence_ref": str(ROOT / "evidence" / "activation-reconcile" / "conflict-round2-second-check.json"),
            "reopen_condition": "Track3 governance batch or substantive per-pair re-adjudication",
        },
        {
            "residual_id": "R-T3BA-03", "level": "M", "status": "OPEN_UNLOCATED",
            "impact_ceiling": "Card55 current material could not be located in authorized read-only surfaces; its citation compliance is UNKNOWN; card55 not fabricated",
            "event_and_deadline": "before Card55 citation audit or claiming card44/54/55 complete reconciliation ; 2027-01-31T23:59:59+08:00",
            "owner_ticket": "T3BA-CARD55-01",
            "compensation": "blind questions built from real card44/card54/current WO materials only; card55 UNLOCATED disclosed in seal and acceptance registry",
            "owner": "Card55 owner / Owner",
            "evidence_ref": str(ROOT / "control" / "start-snapshot.json"),
            "reopen_condition": "Owner or card55 owner provides path/version or confirms absent",
        },
        {
            "residual_id": "R-T3BA-04", "level": "M", "status": "OPEN_CROSS_TRACK_QUEUE",
            "impact_ceiling": "2 real work-order originals are pre-v1.1 and 0/2 compliant; only Track1-S3 own-dir migrated copies are 2/2 allowed",
            "event_and_deadline": "before claiming external work-order gate compliance ; 2027-01-31T23:59:59+08:00",
            "owner_ticket": "T3BA-WO-ADOPT-01",
            "compensation": "frozen real corpus + migration copies + repair queue RQ-T3BA-01/02; originals untouched",
            "owner": "AES / L1-L3 + Gen1 owners",
            "evidence_ref": str(ROOT / "evidence" / "workorders" / "REPAIR-QUEUE.tsv"),
            "reopen_condition": "cross-track adoption receipt or newly versioned WO-CITATION-V1 originals",
        },
        {
            "residual_id": "R-T3BA-05", "level": "M", "status": "OPEN_CROSS_TRACK_QUEUE",
            "impact_ceiling": "Card44 AMBP and Card54 draft do not use WO-CITATION-V1 C11/locator/version digest format; Track2 old fabric interface pins baseline-v1; downstream citation compliance PARTIAL",
            "event_and_deadline": "before claiming Card44/54/55 or Track2 downstream citation compliance ; 2027-03-28T23:59:59+08:00",
            "owner_ticket": "T3BA-DOWNSTREAM-PIN-01",
            "compensation": "downstream pin register + delta revalidation trigger + repair queue RQ-T3BA-03/04/06",
            "owner": "Board / expansion / Track2 owners",
            "evidence_ref": str(ROOT / "evidence" / "workorders" / "downstream-pin-register.json"),
            "reopen_condition": "downstream versioned migration or consumer stop-use receipt",
        },
        {
            "residual_id": "R-T3BA-06", "level": "M", "status": "OPEN_BOUNDARY",
            "impact_ceiling": "External track baseline-v1.1 consumer events remain 0; Card18 Gate5 cannot close; in-ticket blind test is not external work-order dispatch",
            "event_and_deadline": "first real external track consumer work order ; 2027-03-28T23:59:59+08:00",
            "owner_ticket": "T3BA-EXT-CONSUMER-01",
            "compensation": "38/40 correct independent-context blind run (0 misanswer, 2 retrieval gaps) + repair queue + citation/migrated WOs; no fake external event",
            "owner": "Track3 governance / future external consumer owner",
            "evidence_ref": str(ROOT / "evidence" / "s3" / "CARD18-NINE-GATE-WRITEBACK.json"),
            "reopen_condition": "first real external consumer run with dispatch receipt",
        },
        {
            "residual_id": "R-T3BA-07", "level": "M", "status": "OPEN_DOC_GAP",
            "impact_ceiling": "2/40 blind answers were NOT_FOUND (BC-17 ERC four names; BC-20 SUNF本体 definition); baseline-v1.1 doc omits detail needed to answer from doc alone",
            "event_and_deadline": "next baseline minor/patch governance version ; 2027-03-28T23:59:59+08:00",
            "owner_ticket": "T3BA-DOC-GAP-01",
            "compensation": "disclosed in score summary V2 + query registry; no baseline bytes changed",
            "owner": "Track3 baseline document owner",
            "evidence_ref": str(ROOT / "evidence" / "blind-consumer" / "score-summary-v2.json"),
            "reopen_condition": "next baseline doc revision or query-surface clarification",
        },
        {
            "residual_id": "R-T3BA-08", "level": "M", "status": "OPEN_GOVERNANCE_CANDIDATE",
            "impact_ceiling": "Provenance first batch of 24 contains 10 semantic-pending, 7 quality-hold, 7 quality-reject; population recomputed 170,166 vs Track1-S3 170,233; 6 v1 locator snippet hash metadata mismatches",
            "event_and_deadline": "before any provenance batch promotion ; 2027-03-28T23:59:59+08:00",
            "owner_ticket": "T3BA-QUAL-01",
            "compensation": "channel + first batch + source anchors + quality screen; no normative activation",
            "owner": "Track3 governance / quality owner",
            "evidence_ref": str(ROOT / "evidence" / "governance" / "provenance-upgrade" / "CHANNEL.json"),
            "reopen_condition": "next governance batch or semantic review result",
        },
        {
            "residual_id": "R-T3BA-09", "level": "L", "status": "OPEN_DRIFT_OBSERVATION",
            "impact_ceiling": "In-ticket blind consumer answers have 10/40 lexical loser-term hits (question-induced explanatory mentions); raw drift counter nonzero, mostly negation/explanation rather than normative use",
            "event_and_deadline": "before claiming zero drift from in-ticket consumer run ; 2027-01-31T23:59:59+08:00",
            "owner_ticket": "T3BA-DRIFT-01",
            "compensation": "denominator-bearing record + per-answer context + no claim of zero drift; external track still 0 events = nobody using",
            "owner": "Track3 drift checker owner",
            "evidence_ref": str(ROOT / "evidence" / "workorders" / "drift-five-numbers-real.json"),
            "reopen_condition": "drift checker contextual negation handling or consumer output cleanup",
        },
        {
            "residual_id": "R-T3BA-10", "level": "M", "status": "OPEN_UNLOCATED",
            "impact_ceiling": "Card25 original definition file not located; four-source writeback shape reconstructed provisionally from source-mine four-source three-role double-chain document",
            "event_and_deadline": "before treating Card25 four-source writeback as final canonical shape ; 2027-01-31T23:59:59+08:00",
            "owner_ticket": "T3BA-CARD25-01",
            "compensation": "source-mine reconstruction + provisional shape + queue; no fabricated original",
            "owner": "Card25 owner / Owner",
            "evidence_ref": str(ROOT / "evidence" / "s3" / "CARD25-FOUR-SOURCE-WRITEBACK.json"),
            "reopen_condition": "Card25 owner supplies original or confirms provisional shape",
        },
    ]
    for e in entries:
        e["four_fields"] = {
            "impact_ceiling": e["impact_ceiling"],
            "event_and_deadline": e["event_and_deadline"],
            "owner_ticket": e["owner_ticket"],
            "compensation": e["compensation"],
        }
        e["last_evaluated_at_utc"] = now
        e["claim_ceiling"] = CLAIM
    ledger = with_digest({
        "schema": "T3BA-RESIDUAL-LEDGER/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": now,
        "entries": entries,
        "total": len(entries),
        "due_three_carried": ["R-T3-02", "R-T3-04", "R-T3-05B"],
        "status_summary": {
            s: sum(1 for e in entries if e["status"] == s)
            for s in sorted({e["status"] for e in entries})
        },
        "no_blocking_critical_in_residual": True,
        "note": "R-T3-02/04/05B remain open with four fields; no fake closure; no baseline mutation.",
    })
    write_json(OUT / "residual-ledger.json", ledger)
    write_text(OUT / "CARD16-RESIDUAL-WRITEBACK.json", json.dumps({
        "schema": "T3BA-CARD16-RESIDUAL-WRITEBACK/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": now,
        "writeback_shape": {
            "required_columns": [
                "residual_id", "level", "status", "impact_ceiling", "event_and_deadline",
                "owner_ticket", "compensation", "owner", "evidence_ref", "reopen_condition",
                "last_evaluated_at_utc", "claim_ceiling",
            ],
            "four_fields_required": ["impact_ceiling", "event_and_deadline", "owner_ticket", "compensation"],
            "status_values": ["PROPOSED_OPEN_UNKNOWN_INVESTIGATED", "PROPOSED_OPEN_CHANNEL_AND_FIRST_BATCH",
                              "PROPOSED_OPEN_OFFDISK_PACK_READY_NO_AUTH", "OPEN_GOVERNANCE_CANDIDATE",
                              "OPEN_CROSS_TRACK_QUEUE", "OPEN_BOUNDARY", "OPEN_DOC_GAP",
                              "OPEN_UNLOCATED", "OPEN_DRIFT_OBSERVATION"],
        },
        "rows": [
            {
                "residual_id": e["residual_id"], "level": e["level"], "status": e["status"],
                "impact_ceiling": e["impact_ceiling"], "event_and_deadline": e["event_and_deadline"],
                "owner_ticket": e["owner_ticket"], "compensation": e["compensation"],
                "owner": e["owner"], "evidence_ref": e["evidence_ref"],
                "reopen_condition": e["reopen_condition"], "last_evaluated_at_utc": e["last_evaluated_at_utc"],
                "claim_ceiling": CLAIM,
            }
            for e in entries
        ],
        "row_count": len(entries),
    }, ensure_ascii=False, indent=2))
    return ledger


def build_rt3_specific() -> None:
    # R-T3-02 investigation
    cost_ledger_path = ROOT / "COST-LEDGER.json"
    cost = read_json(cost_ledger_path) if cost_ledger_path.exists() else {}
    r02 = with_digest({
        "schema": "T3BA-R-T3-02-TOKEN-UNKNOWN-INVESTIGATION/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "question": "Can T3BA report per-module token cost?",
        "finding": "UNKNOWN_PER_MODULE_TOKEN_COST",
        "evidence": {
            "per_module_meter_present": False,
            "wall_clock_instrumented": True,
            "work_units_recorded": True,
            "native_goal_telemetry": cost.get("native_goal_telemetry", {"status": "recording_pending"}),
            "real_spend_usd": 0,
            "api_equivalent_cost": "UNKNOWN",
        },
        "interpretation": "Native goal aggregate telemetry (if present) is not a per-module meter and is not used as a budget or stop gate; Track3 harness has no per-module token instrumentation. No token cost is fabricated.",
        "status": "PROPOSED_OPEN_UNKNOWN_INVESTIGATED",
        "four_fields": {
            "impact_ceiling": "per-module token cost UNKNOWN; no shrinkage/stop",
            "event_and_deadline": "before any token-level cost claim or hard token budget gate ; 2027-01-31T23:59:59+08:00",
            "owner_ticket": "T3-V11-COST-01 / T3BA-COST-01",
            "compensation": "wall clock + work units + aggregate telemetry snapshot; token=UNKNOWN",
        },
    })
    write_json(OUT / "R-T3-02-investigation.json", r02)

    # R-T3-04 bridge
    channel = read_json(ROOT / "evidence" / "governance" / "provenance-upgrade" / "CHANNEL.json")
    r04 = with_digest({
        "schema": "T3BA-R-T3-04-UPGRADE-CHANNEL-BRIDGE/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "residual_id": "R-T3-04",
        "channel_ref": str(ROOT / "evidence" / "governance" / "provenance-upgrade" / "CHANNEL.json"),
        "channel_digest": channel["digest"],
        "baseline_bytes_modified": False,
        "population": channel["candidate_population"],
        "first_batch": {
            "n": channel["first_batch_n"],
            "verdicts": channel["first_batch_verdicts"],
            "no_normative_activation": True,
        },
        "status": "PROPOSED_OPEN_CHANNEL_AND_FIRST_BATCH",
        "four_fields": {
            "impact_ceiling": "172,411 PROVENANCE_ONLY concepts not individually human-reviewed; excluded from normative spec",
            "event_and_deadline": "before any PROVENANCE_ONLY concept promoted to normative spec ; 2027-03-28T23:59:59+08:00",
            "owner_ticket": "T3-V11-QUAL-01 / T3BA-QUAL-01",
            "compensation": "upgrade channel + first batch 24 + source anchor checks; no normative activation",
        },
    })
    write_json(OUT / "R-T3-04-bridge.json", r04)

    # R-T3-05B portable seal kit + off-disk request pack.
    kit = OUT / "R-T3-05B-portable-seal-kit"
    kit.mkdir(parents=True, exist_ok=True)
    src_receipt = SOURCE_ARCHIVE / "SOURCE-ARCHIVE-RECEIPT.json"
    src_manifest = SOURCE_ARCHIVE / "SOURCE-ARCHIVE-MANIFEST.json"
    acc_registry = ACC / "ACCEPTANCE-STATUS-REGISTER.json"
    files_to_copy = [
        src_receipt,
        src_manifest,
        T3_BASE / "BASELINE-MANIFEST.json",
        T3_BASE / "PACK-DIGEST.json",
        T3V11 / "evidence" / "post-acceptance" / "OWNER-ACCEPTANCE-RECEIPT.json",
    ]
    copied = []
    for p in files_to_copy:
        if p.exists():
            dst = kit / p.name
            shutil.copyfile(p, dst)
            copied.append({"name": p.name, "source_path": str(p), "sha256": sha256_file(dst), "bytes": dst.stat().st_size})
    if acc_registry.exists():
        dst = kit / "ACCEPTANCE-STATUS-REGISTER.json"
        shutil.copyfile(acc_registry, dst)
        copied.append({"name": dst.name, "source_path": str(acc_registry), "sha256": sha256_file(dst), "bytes": dst.stat().st_size})
    verify_text = (
        "import hashlib,json,sys\n"
        "from pathlib import Path\n"
        "manifest=json.load(open(Path(__file__).parent/'SOURCE-ARCHIVE-MANIFEST.json',encoding='utf-8'))\n"
        "root=Path(sys.argv[1]) if len(sys.argv)>1 else None\n"
        "if root is None: raise SystemExit('usage: verify_source_archive.py <offdisk_source_mine_root>')\n"
        "bad=[]; n=0\n"
        "for it in manifest.get('items', manifest.get('entries', [])):\n"
        "    if not isinstance(it,dict) or it.get('kind')!='file': continue\n"
        "    p=root/it.get('path','')\n"
        "    if not p.exists(): bad.append(('missing',str(p))); continue\n"
        "    h=hashlib.sha256(); f=open(p,'rb')\n"
        "    for b in iter(lambda:f.read(1<<20),b''): h.update(b)\n"
        "    f.close(); n+=1\n"
        "    if h.hexdigest()!=it.get('sha256'): bad.append(('sha',str(p)))\n"
        "print(json.dumps({'checked_files':n,'bad':bad[:20],'bad_count':len(bad),'ok':len(bad)==0}))\n"
    )
    write_text(kit / "verify_source_archive.py", verify_text)
    write_text(kit / "COPY-INSTRUCTIONS.md",
        "# Portable source seal kit (R-T3-05B)\n\n"
        "This kit contains manifests, receipt, acceptance registry and verifier. It does NOT contain the 757 MB source-mine bytes and is NOT an off-disk second copy by itself.\n\n"
        "When Owner authorizes an off-disk target:\n"
        "1. Copy `C:\\Projects\\Agent_Workspace\\E12 & SUNF-VNMCE_Workspace\\資料庫\\SWNF資料庫` recursively to the authorized target, preserving relative paths.\n"
        "2. Run `python verify_source_archive.py <offdisk_source_mine_root>`.\n"
        "3. Require `ok=true`, files_checked=5,985, bad_count=0 and tree digest match to `sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb`.\n"
        "4. Record off-disk target path and readback receipt in shared ledger.\n\n"
        "Until then `off_disk_copy_completed=false`; R-T3-05B remains open.\n"
    )
    zip_path = OUT / "R-T3-05B-portable-seal-kit.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(kit.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(kit).as_posix())
    request = with_digest({
        "schema": "T3BA-R-T3-05B-OFFDISK-REQUEST-PACK/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "request_to": "Owner / storage owner",
        "request": "Authorize an off-disk target for a second copy of the source mine (5,985 files / 933 dirs / 757,694,770 bytes).",
        "why": "R-T3-05B single-disk loss risk; no authorized off-disk writable root exists at this time.",
        "source_mine": {
            "path": r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\資料庫\SWNF資料庫",
            "files": 5985, "dirs": 933, "bytes": 757694770,
            "tree_digest": "sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb",
            "archive_receipt": str(src_receipt),
            "archive_receipt_sha256": sha256_file(src_receipt) if src_receipt.exists() else None,
        },
        "portable_kit": {
            "dir": str(kit),
            "zip": str(zip_path),
            "zip_sha256": sha256_file(zip_path),
            "zip_bytes": zip_path.stat().st_size,
            "contents": copied,
            "does_not_include_source_bytes": True,
        },
        "authorization_required": ["authorized off-disk target path", "write permission for that target", "Owner approval"],
        "off_disk_copy_completed": False,
        "not_claiming_complete": True,
        "verification_steps": [
            "copy source mine recursively to authorized target",
            "run kit verify_source_archive.py <offdisk_root>",
            "require 5,985 files hashed 0 mismatch and tree digest match",
            "append readback receipt to shared ledger",
        ],
        "four_fields": {
            "impact_ceiling": "5,985 files / 933 dirs / 757,694,770 bytes have no off-disk second copy; single-disk loss risk",
            "event_and_deadline": "Owner provides authorized off-disk target OR before single-disk failure/migration ; 2027-03-28T23:59:59+08:00",
            "owner_ticket": "T3-V11-SEAL-OFFDISK-01 / T3BA-SEAL-OFFDISK-01",
            "compensation": "portable seal kit + verifier + off-disk request pack; source ACL and hashes; no off-disk redundancy yet",
        },
    })
    write_json(OUT / "R-T3-05B-offdisk-request-pack.json", request)
    write_text(OUT / "R-T3-05B-OFFDISK-REQUEST-PACK.md",
        "# Off-disk copy request pack (R-T3-05B)\n\n"
        "- Source mine: 5,985 files / 933 dirs / 757,694,770 bytes; tree digest `sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb`.\n"
        "- Authorized off-disk target: **none supplied**; off-disk copy NOT completed.\n"
        "- Portable kit: `R-T3-05B-portable-seal-kit.zip` (manifests + verifier + instructions; does not embed 757MB source).\n"
        "- Request: provide authorized target path and write permission; then copy source, run verifier, record readback.\n"
        "- R-T3-05B remains open until that happens.\n"
    )


def build_authority_registry() -> dict:
    manifest = read_json(T3_BASE / "BASELINE-MANIFEST.json")
    pack_rec = read_json(T3_BASE / "PACK-DIGEST.json")
    version = read_json(T3_BASE / "VERSION.json")
    oa = read_json(T3V11 / "evidence" / "post-acceptance" / "OWNER-ACCEPTANCE-RECEIPT.json")
    reg_rows = read_tsv(T3_BASE / "concept-registry-v1.1.tsv")
    conf_rows = read_tsv(T3_BASE / "conflicts-v1.1.tsv")
    registry = with_digest({
        "schema": "T3BA-ACCEPTANCE-STATUS-AUTHORITY-REGISTER/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "authority_scope": "Current acceptance-status lookup for baseline-v1.1; read-only derivative; does not modify baseline-v1.1 bytes and does not replace Owner acceptance receipt.",
        "baseline_version": "baseline-v1.1",
        "current_acceptance_status": "OWNER_ACCEPTED",
        "accepted_by": oa.get("owner"),
        "accepted_at_local": oa.get("owner_acceptance_time_local"),
        "owner_decision": oa.get("owner_decision"),
        "owner_quote": oa.get("owner_quote"),
        "acceptance_receipt_path": str(T3V11 / "evidence" / "post-acceptance" / "OWNER-ACCEPTANCE-RECEIPT.json"),
        "acceptance_receipt_sha256": sha256_file(T3V11 / "evidence" / "post-acceptance" / "OWNER-ACCEPTANCE-RECEIPT.json"),
        "baseline_pack_digest": manifest.get("pack_digest"),
        "baseline_pack_digest_recomputed": PACK_DIGEST,
        "baseline_manifest_sha256": sha256_file(T3_BASE / "BASELINE-MANIFEST.json"),
        "baseline_file_count": manifest.get("file_count"),
        "baseline_bytes_total": manifest.get("bytes_total"),
        "baseline_manifest_sha256_matches": sha256_file(T3_BASE / "BASELINE-MANIFEST.json") == oa.get("accepted_object", {}).get("manifest_sha256"),
        "baseline_pack_digest_matches": manifest.get("pack_digest") == oa.get("accepted_object", {}).get("pack_digest") == PACK_DIGEST,
        "stale_status_warning": {
            "stale_files": {
                "PACK-DIGEST.json": {"status": pack_rec.get("status"), "owner_acceptance_present": "owner_acceptance" in pack_rec},
                "BASELINE-MANIFEST.json": {"status": manifest.get("status"), "owner_acceptance": manifest.get("owner_acceptance")},
                "VERSION.json": {"owner_acceptance": version.get("owner_acceptance"), "technical_status": version.get("technical_status")},
            },
            "cause": "These files were frozen before Owner acceptance and remain byte-identical per no-byte-change rule.",
            "authority_resolution": "For acceptance-status queries, read this register + evidence/post-acceptance/OWNER-ACCEPTANCE-RECEIPT.json. Do not edit baseline-v1.1 bytes to normalize stale status strings.",
            "v11_bytes_modified": False,
        },
        "current_citation_surface": {
            "adopted_concepts": len(reg_rows),
            "provenance_only_forbidden_as_spec": 172411,
            "conflicts_total": len(conf_rows),
            "conflicts_resolved": sum(1 for r in conf_rows if r.get("status") == "RESOLVED"),
            "canonical_registry": str(T3_BASE / "concept-registry-v1.1.tsv"),
            "canonical_registry_sha256": sha256_file(T3_BASE / "concept-registry-v1.1.tsv"),
            "canonical_conflicts": str(T3_BASE / "conflicts-v1.1.tsv"),
            "canonical_conflicts_sha256": sha256_file(T3_BASE / "conflicts-v1.1.tsv"),
            "canonical_baseline_doc": str(T3_BASE / "BASELINE-V1.1.md"),
            "canonical_baseline_doc_sha256": sha256_file(T3_BASE / "BASELINE-V1.1.md"),
            "interfaces_dir": str(T3V11 / "interfaces"),
            "citation_format": "WO-CITATION-V1: baseline_version=baseline-v1.1; version_digest; concept_id=C11-xxxxxxxxxxxx; locator=<primary_item_id>:<primary_line>; claim_ceiling=TEST_ENV_ONLY",
            "inline_format": "[C11-xxxxxxxxxxxx|locator|baseline-v1.1|v1:sha256:739405...full...]",
            "reference_spec_allowed": "306 adopted concepts only",
            "forbidden": ["direct source mine as normative spec", "discussion draft as normative", "PROVENANCE_ONLY as normative spec", "sealed aliases as canonical", "loser terms"],
        },
        "downstream_query_entry": {
            "human_doc": str(ACC / "ACCEPTANCE-STATUS-REGISTER.md"),
            "json_registry": str(ACC / "ACCEPTANCE-STATUS-REGISTER.json"),
            "query_script": str(ACC / "query_baseline_status.py"),
            "examples": [
                "python query_baseline_status.py status",
                "python query_baseline_status.py concept C11-5d2720ce52e3",
                "python query_baseline_status.py conflict CF-01",
            ],
        },
        "downstream_state": {
            "track2_current_interface": "VERIFIED_V1.1",
            "card44": "UNPINNED_CITATION_FORMAT_REPAIR_QUEUE",
            "card54": "NO_C11_CITATION_FORMAT_REPAIR_QUEUE",
            "card55": "UNLOCATED",
            "t3ba_repair_queue": str(ROOT / "evidence" / "workorders" / "REPAIR-QUEUE.tsv"),
        },
        "claim_ceiling": CLAIM,
        "host_authenticity_verified": False,
        "private_deliverable_accepted": True,
        "not_authorization_for": oa.get("owner_acceptance_is_not_authorization_for", []),
    })
    write_json(ACC / "ACCEPTANCE-STATUS-REGISTER.json", registry)
    write_text(ACC / "ACCEPTANCE-STATUS-REGISTER.md",
        "# Acceptance status authority register — baseline-v1.1\n\n"
        "- Current acceptance: **OWNER_ACCEPTED** (2026-12-29T08:47:57+08:00; receipt `evidence/post-acceptance/OWNER-ACCEPTANCE-RECEIPT.json`).\n"
        f"- Pack digest: `{PACK_DIGEST}`; manifest sha256 `{sha256_file(T3_BASE / 'BASELINE-MANIFEST.json')}`.\n"
        "- **Stale status warning**: baseline-v1.1 `PACK-DIGEST.json` / `BASELINE-MANIFEST.json` / `VERSION.json` still contain pre-acceptance pending strings; those bytes are frozen and **not modified**. Use this register + Owner acceptance receipt for current status lookup.\n"
        "- Citation surface: 306 adopted concepts; 21 conflicts resolved; 172,411 PROVENANCE_ONLY forbidden as normative spec; WO-CITATION-V1 required (baseline_version + version_digest + concept_id + locator + claim_ceiling).\n"
        "- Query entry: `python query_baseline_status.py status | concept <id-or-name> | conflict <id-or-topic>` in this directory.\n"
        "- Authority does NOT extend to S3 global pass, Gen2, enforce, SUNF assembly, external publication, spend, credentials, or off-disk write.\n"
    )
    query_script = r'''"""Query baseline-v1.1 acceptance status, concepts, and conflicts (read-only)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
T3_BASE = ROOT.parent / "TRACK3-BASELINE-V1.1-2026-12-28" / "baseline-v1.1"
STATUS = HERE / "ACCEPTANCE-STATUS-REGISTER.json"

def rows(path):
    import csv
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))

def main():
    args = sys.argv[1:]
    status = json.loads(STATUS.read_text(encoding="utf-8"))
    if not args or args[0] == "status":
        print(json.dumps({k: status[k] for k in (
            "baseline_version", "current_acceptance_status", "accepted_at_local",
            "baseline_pack_digest", "baseline_manifest_sha256", "stale_status_warning",
            "current_citation_surface", "downstream_query_entry")}, ensure_ascii=False, indent=2))
        return 0
    if args[0] == "concept" and len(args) > 1:
        key = args[1].strip().casefold()
        for r in rows(T3_BASE / "concept-registry-v1.1.tsv"):
            blob = "\t".join(str(v) for v in r.values()).casefold()
            if key in blob:
                print(json.dumps({k: r[k] for k in (
                    "concept_id", "canonical_name", "status", "category", "definition",
                    "primary_item_id", "primary_line", "version_digest")}, ensure_ascii=False, indent=2))
                return 0
        print("NOT_FOUND")
        return 2
    if args[0] == "conflict" and len(args) > 1:
        key = args[1].strip().casefold()
        for r in rows(T3_BASE / "conflicts-v1.1.tsv"):
            blob = "\t".join(str(v) for v in r.values()).casefold()
            if key in blob:
                print(json.dumps(r, ensure_ascii=False, indent=2))
                return 0
        print("NOT_FOUND")
        return 2
    print("usage: query_baseline_status.py status | concept <id-or-name> | conflict <id-or-topic>")
    return 2

if __name__ == "__main__":
    raise SystemExit(main())
'''
    write_text(ACC / "query_baseline_status.py", query_script)
    return registry


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    ACC.mkdir(parents=True, exist_ok=True)
    ledger = build_residuals()
    build_authority_registry()  # create registry before copying to portable kit
    build_rt3_specific()
    # Add residual/queue addendum items to repair queue.
    rq_path = ROOT / "evidence" / "workorders" / "REPAIR-QUEUE.tsv"
    base_rows = read_tsv(rq_path) if rq_path.exists() else []
    existing = {r["id"] for r in base_rows}
    add_rows = [
        {"id": "RQ-T3BA-08", "target_track": "Track3 baseline doc", "issue": "2/40 independent blind answers NOT_FOUND (BC-17 ERC four names, BC-20 SUNF本体 definition) because baseline-v1.1 doc lacks explicit detail.", "evidence": str(ROOT / "evidence" / "blind-consumer" / "score-summary-v2.json"), "action_requested": "Next minor/patch baseline doc clarify ERC names and SUNF本体 distinction; do not edit baseline-v1.1 bytes now.", "status": "OPEN_DOC_GAP", "recheck_trigger": "next baseline doc version", "owner": "Track3 baseline doc owner"},
        {"id": "RQ-T3BA-09", "target_track": "Track3 drift checker", "issue": "In-ticket blind answers trigger 10/40 lexical loser hits, largely question-induced explanatory negation (Hermes/薄契約層), raw drift counter nonzero.", "evidence": str(ROOT / "evidence" / "workorders" / "drift-five-numbers-real.json"), "action_requested": "Consider context-aware negation handling or provenance channel for consumer answers; disclose raw denominator now.", "status": "OPEN_DRIFT_OBSERVATION", "recheck_trigger": "checker rule update or cleaned consumer output", "owner": "Track3 drift checker owner"},
        {"id": "RQ-T3BA-10", "target_track": "Card25 owner", "issue": "Card25 original definition file not located; four-source writeback reconstructed provisionally from source mine.", "evidence": str(ROOT / "evidence" / "s3" / "CARD25-FOUR-SOURCE-WRITEBACK.json"), "action_requested": "Provide Card25 original or confirm provisional four-source shape.", "status": "OPEN_UNLOCATED", "recheck_trigger": "Card25 original supplied", "owner": "Card25 owner / Owner"},
        {"id": "RQ-T3BA-11", "target_track": "Track3 / Track1", "issue": "R-T3-04 provenance population recomputed 170,166 vs Track1-S3 170,233; first batch has 7 quality rejects/7 holds/10 semantic-pending; 6 v1 locator snippet SHA metadata mismatches.", "evidence": str(ROOT / "evidence" / "governance" / "provenance-upgrade" / "CHANNEL.json"), "action_requested": "Governance batch clarify population/locator SHA metadata; keep channel non-normative until review.", "status": "OPEN_GOVERNANCE_CANDIDATE", "recheck_trigger": "next Track3 governance batch", "owner": "Track3 governance owner"},
    ]
    for r in add_rows:
        if r["id"] not in existing:
            base_rows.append(r)
    if base_rows:
        write_tsv(rq_path, base_rows, fields=["id", "target_track", "issue", "evidence", "action_requested", "status", "recheck_trigger", "owner"])
    print(json.dumps({
        "residual_total": ledger["total"],
        "r_t3_carried": ledger["due_three_carried"],
        "r_t3_02": "UNKNOWN_INVESTIGATED",
        "r_t3_04": "CHANNEL_AND_FIRST_BATCH",
        "r_t3_05B": "PORTABLE_KIT_AND_REQUEST_NO_OFFDISK",
        "authority_registry_digest": read_json(ACC / "ACCEPTANCE-STATUS-REGISTER.json")["digest"],
        "repair_queue_count": len(base_rows),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
