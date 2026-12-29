# EXPORT NOTE — TRACK1 public reference

- 來源：`TRACK1-GENIE-MAKER-BUILD-2026-12-29`（本地私有票根目錄）；本目錄是**去識別衍生匯出**，不是 raw private bytes 的逐位元副本。
- 去識別：Windows 磁碟路徑→`<TICKET_ROOT>`/`<SWNF_WORKSPACE>`/`<E12_WORKSPACE>`/`<AGENT_WORKSPACE>`/`<LOCAL_PATH>`；家目錄→`<HOME>`；暫存→`<TEMP>`；Python/Git 執行檔→`<PYTHON>`/`<GIT_EXE>`；本機 runtime IDs→`<REDACTED_LOCAL_RUNTIME_ID>`。
- 排除：raw zip archive、seal/readback 與 restore 副本、closure 上推腳本、憑證檔（不複製、不引用其值）、`__pycache__`、`.pytest_cache`、DB/二進位/壓縮檔、log。
- 憑證：無任何 API key/token/private key 被複製；上推前全量 secret scan（含實際 GitHub token 值比對）零命中。
- 雜湊：本目錄 `PUBLIC-MANIFEST.json` 記錄每個公開檔的 `public_sha256`（及可用時 `raw_sha256` 作 provenance）；歷史收據/封存 manifest 內的 sha256 指向本地 raw 檔，不等於公開檔雜湊。
- 接受與邊界：Owner 2026-12-29 10:46 ACCEPT 本票交付（含 Gen1 待接受一次呈請）；宣稱上限 `TEST_ENV_ONLY`；S3 HOLD、ACC-2 未啟用、soak 未經時、殘餘照列。
