from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from card5enforce.criterion import build_criterion_document, verify_criterion_document  # noqa: E402
from card5enforce.util import now_utc, write_json, write_text  # noqa: E402


def main() -> int:
    doc = build_criterion_document()
    verify = verify_criterion_document(doc)
    policy_dir = ROOT / "policy"
    policy_dir.mkdir(parents=True, exist_ok=True)
    write_json(policy_dir / "CRITERION-REVISION-FINAL.json", doc)
    write_json(ROOT / "state" / "criterion-pin.json", {
        "criterion_id": doc["criterion_id"],
        "criterion_revision": doc["criterion_revision"],
        "criterion_digest": doc["criterion_digest"],
        "thresholds_sha256": "sha256:" + __import__("hashlib").sha256(
            json.dumps(doc["thresholds"], sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest(),
        "pinned_at_utc": now_utc(),
        "note": "Thresholds frozen at Owner adoption; any change triggers CRITERION_DIGEST_MISMATCH.",
    })
    md = f"""# 卡5 Full-Enforce 最終判準（Owner 2026-12-29 17:38 採用）

- Criterion ID：`{doc['criterion_id']}`
- Criterion revision：`{doc['criterion_revision']}`
- Criterion digest：`{doc['criterion_digest']}`
- Owner 採用全文：
  > {doc['owner_adoption']['adopted_text']}
- 生效路徑：`SHARED-RECEIPT-ACCOUNT.jsonl` 單一治理批次入帳點；append 後 readback + hash chain 驗證。
- 分母：clean 真件 ≥ 300、確認誤擋 0；116 現值不足，維持不啟用。
- 分段：workorder_type / source / rule 三元組凍結；每段 n ≥ 73、誤擋 0；n=73 零誤擋 Wilson 雙側 95% 上界（z=1.96）={doc['wilson_formula']['upper_at_n_73_k_0']:.9f} < 0.05；新來源自動建段且預設 SHADOW。
- Soak：72h 到期且期間 clean ≥ 30、護欄零觸發、到期重判通過。
- 假壞件：分段注入覆蓋完整、漏放 0。
- 啟用前：第二席 fresh-context 從原始收據重算 blocking 0。
- Peeking 防護：判準 digest 釘死；任何門檻變更 → `CRITERION_DIGEST_MISMATCH` fail-closed；不得看數據改門檻。
- 追溯口徑：自 2026-12-29T09:38:00Z 起所有 Card5 full-enforce 評估適用最終判準；舊 candidate／舊門檻結果不得作為最終判準證明；分母成員不因判準版本改變而重吵，但 full-enforce 證據 epoch 重新起算。
"""
    write_text(policy_dir / "CRITERION-REVISION-FINAL.md", md)
    write_text(policy_dir / "PEEKING-PROTECTION.md", """# Peeking Protection

1. 判準全文與門檻於 Owner 採用時凍結；`state/criterion-pin.json` 綁定 criterion digest。
2. 每次評估先驗 digest；任何門檻／公式／分段欄位變更即 `CRITERION_DIGEST_MISMATCH`，所有啟用路徑 fail-closed。
3. 數據觀察不得成為修改門檻的輸入；若必須修訂，只能另立新 criterion revision 並重新走治理批次，舊 revision 證據不混用。
4. 實作含 peeking drill：嘗試在觀察後改 z/n 門檻 → 被 executor 拒絕並留下決策事件。
""")
    print(json.dumps({"ok": verify["ok"], "verify": verify, "criterion_digest": doc["criterion_digest"]}, ensure_ascii=False))
    return 0 if verify["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
