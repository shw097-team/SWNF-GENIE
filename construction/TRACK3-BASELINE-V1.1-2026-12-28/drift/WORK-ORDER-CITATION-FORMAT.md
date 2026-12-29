# 工單引用格式 — `WO-CITATION-V1`

任何 baseline-v1.1 工單／設計正文必須同時帶：

- `baseline_version=baseline-v1.1`
- `version_digest=v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`（或 v1.1 pack digest）
- `concept_id=C11-xxxxxxxxxxxx`（必須存在於 `concept-registry-v1.1.tsv`）
- `locator=<source_item_id>:<line>`（或 `PACK39:line`、`PACK40:line`、`V3-STANDARD:line`、`OWNER-INSTRUCTION-…`、`RESEARCH-01…`）
- `claim_ceiling=TEST_ENV_ONLY`

行內引用格式：`[C11-5d2720ce52e3|L0-004979:350|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]`。

術語正名必須使用 canonical name；封存別名只可查表，不可取代正名。源礦直接引文只能走 provenance 通道：`PROVENANCE_CHANNEL`＋`TRACE-ID: <id>`，並寫入 `drift/provenance-trace.jsonl`；不得出現在規範正文。討論稿無施工位。
