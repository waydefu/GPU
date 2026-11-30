# GPT 評估輸送層修正（評分不變）

在讀取任何 Hermes 模型回答、修改任何被測規則之前，Hermes v0.23.4 的 `--format stream-json` 兩題均 exit 2：該介面拒絕 `--run-budget`；無模型回覆、無模型 usage。保留兩格作為框架失敗證據。

替代前後對照固定為 `hermes chat --cli --oneshot -Q`（移除 `--format stream-json`）並保留原 prompt、cwd、模型、推理、`--source tool --max-turns 12 --run-budget 75`、110 秒外部上限與間隔。這是傳輸修正，不調整凍結的評分、題目或門檻。依本機 `hermes_cli/cli_init_mixin.py:41–58` 及 `gateway/session_policy.py:645–651`，classic 會把明確 run budget 帶至新會話。工具軌跡與 token 只用這次合成會話 ID 讀取，取不到記 `N/A`。Codex 的方法不變。
