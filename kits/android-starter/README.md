# Android 一鍵安裝包：Ubuntu 桌面 + Claude Code + Codex

在 Android 手機或平板上裝好一套可以用的 Linux 工作環境：

- **Ubuntu 24.04 桌面**（XFCE），用 Termux:X11 App 顯示，可以接外接螢幕、滑鼠鍵盤
- **繁體中文**：介面、字型、新酷音輸入法（`Ctrl+空白鍵` 切換中英）
- **AI 助手**：Claude Code（Anthropic）與 Codex CLI（OpenAI，GPT 系列），各用自己的帳號登入
- **常用小工具**：git、GitHub CLI（`gh`）、Python、Node.js、ripgrep、fd、jq、htop、tmux、nano
- **通用技能包** agent-skills（讓 Claude Code 照固定流程除錯、審查、規劃）
- 一份給 AI 助手的**基本規則**：一律繁中、講白話、危險操作先問（`~/.claude/CLAUDE.md`、`~/.codex/AGENTS.md`，可以自己改；重跑安裝不會覆寫）

不需要 root，不會動到手機原本的系統。Ubuntu 裝在專屬的容器 `starter-ubuntu`，手機上原本若有別的 Ubuntu，裡面的資料不會被動到；但要注意：安裝會建立（或覆寫同名的）`desktop`、`desktop-stop`、`ubuntu` 三個指令；別的 Ubuntu 的 XFCE 桌面正在跑時，`desktop` 只會切過去、不會再開一個，`desktop-stop` 也會把它關掉。

## 需要準備

- Android 7 以上、64 位元（ARM64）的手機或平板；建議 8 GB 記憶體以上
- 約 **6 GB** 可用空間、穩定的 Wi‑Fi（第一次安裝會下載 1–2 GB，約 20–40 分鐘）
- Claude 與 ChatGPT 帳號，方案要包含 Claude Code／Codex 的使用權（以兩家官網當下的方案說明為準），**各自登入自己的**

## 安裝步驟

### 1. 裝兩個 App（Android 規定 App 只能手動裝）

| App | 下載 | 選哪個檔 |
|---|---|---|
| **Termux**（手機上的 Linux 終端機） | [GitHub Releases](https://github.com/termux/termux-app/releases/latest) | `termux-app_…_arm64-v8a.apk` |
| **Termux:X11**（顯示 Linux 桌面） | [GitHub nightly](https://github.com/termux/termux-x11/releases/tag/nightly) | `termux-x11-default-release.apk` |
| Termux:Widget（可選：桌面捷徑按鈕） | [GitHub Releases](https://github.com/termux/termux-widget/releases/latest) | `termux-widget-app_…+github.debug.apk` |

> 三個 App 都從上面的 GitHub 連結下載，不要混用 Google Play 或 F-Droid 的版本（簽章不同，App 之間會無法搭配）。手機上已經有別的來源裝的 Termux，請先解除安裝。安裝時若手機說「不明來源」，允許瀏覽器安裝 App 即可。

### 2. 打開 Termux，貼上這一行，按 Enter

```bash
curl -fsSL https://github.com/waydefu/GPU/releases/download/android-starter-v1/install.sh | bash
```

接著等它跑完（中途不用回答任何問題）。看到「安裝完成！」就好了。
安裝時請讓 Termux 留在前景、螢幕不要關，避免被系統暫停。

**中斷了？** 再貼一次同一行就好，已完成的步驟會跳過。

### 3. 開始使用

在 Termux 輸入：

| 指令 | 做什麼 |
|---|---|
| `desktop` | 開啟 Ubuntu 桌面，會自動切到 Termux:X11 |
| `desktop-stop` | 關閉桌面 |
| `ubuntu` | 進入 Ubuntu 文字介面（Claude、Codex 在這裡用） |

裝了 Termux:Widget 的話，在手機桌面加入「Termux:Widget」小工具，會出現「啟動桌面」「關閉桌面」兩個按鈕。

### 4. 登入 AI 助手（第一次）

```bash
ubuntu
```

```bash
claude
```

照畫面登入 Claude。它會給一個網址：複製到手機瀏覽器開啟、登入，把拿到的代碼貼回終端機。

```bash
codex login --device-auth
```

照畫面用 ChatGPT 帳號登入（同樣是開網址、輸入代碼）。之後輸入 `codex` 就能用。

## 常見問題

**桌面用一用突然整個關掉，Termux 顯示 `[Process completed (signal 9)]`**
Android 12 以上會限制背景子程序數量（phantom process killer）。
- Android 14 以上：開「開發人員選項」→ 打開「停用子程序限制」（Disable child process restrictions）。
- Android 12、13：需要用電腦或無線偵錯下 ADB 指令，做法見 Termux 官方整理的[這則說明](https://github.com/termux/termux-app/issues/2366#issuecomment-1237468220)。
另外到 Android 設定把 Termux 的電池用量設成「不限制」。

**Termux:X11 畫面全黑**
先回 Termux 確認 `desktop` 沒有報錯；再執行 `desktop-stop` 後重新 `desktop`。仍然黑屏的話，在 Termux:X11 的偏好設定裡把「Display resolution mode」改成 native 再試。

**沒有聲音**
`desktop` 會自動啟動音訊。若還是沒聲音，執行 `desktop-stop` 再 `desktop`。

**中文輸入**
桌面裡按 `Ctrl+空白鍵` 切換新酷音。設定在選單 → 設定 → Fcitx 5 設定。

**瀏覽器**
Ubuntu 24.04 的 Firefox／Chromium 套件需要 snap，在這個環境不能用。上網、登入請用手機本身的瀏覽器。

**要看安裝紀錄**
在 Termux：`less ~/android-starter-install.log`

## 移除

在 Termux 執行（會刪掉 Ubuntu 裡所有資料，無法復原）：

```bash
desktop-stop; proot-distro remove starter-ubuntu; rm -f $PREFIX/bin/desktop $PREFIX/bin/desktop-stop $PREFIX/bin/ubuntu ~/.shortcuts/啟動桌面 ~/.shortcuts/關閉桌面
```

要全部清掉的話，直接解除安裝 Termux 與 Termux:X11 兩個 App。

## 給維護者

- 安裝程式只有一個檔：[`install.sh`](install.sh)。Ubuntu 那半段可用 `bash install.sh --print-ubuntu-stage` 印出。
- CI（`.github/workflows/android-starter-kit.yml`）在 arm64 機器上用手機會裝的同一個 `ubuntu:24.04` 映像跑完 Ubuntu 半段、重跑一次確認可重複執行，再用虛擬螢幕啟動桌面並截圖。Termux 半段只能在手機上跑，CI 只做語法檢查與「不在 Termux 就拒絕」的測試。
- 不含任何帳號、金鑰或個人設定；登入一律由使用者自己完成。
