# f8d6 手機建置與審查（D1 第 1 步，2026-12-02，手機本機）

- 授權：使用者 2026-12-02 在本會話說「授權第 1 步」，範圍是「f8d6 審查＋手機建置，不部署」。daemon **沒有啟動**，也沒有安裝到任何路徑。
- 來源：main `b3305dc` 的 `device-packs/ca1/f8d6.c`、`build-f8d6.sh`（sha256 見 `inputs-and-output.sha256`）。job：`~/f8x-f8d6-build-20261202/`。
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。

## 建置結果：6 項 readelf 檢查全部 PASS（`f8d6.hardening.txt`）

- 允許清單：tracer 路徑由 `readlink /proc/<TracerPid>/exe` 讀出，沒有手寫。Termux 原生讀到的值與 PRoot guest 內讀到的相同，都是 `/data/data/com.termux/files/home/build/proot-fast/out8/bin/proot-fast8`，也已經是 canonical 路徑（`readlink -f` 不變），sha256 是現役的 `4a6bc677…7660`（見 `build-run.log`）。
- 編譯器 clang 21.1.8（Termux／Bionic），0 個警告。產物 sha256 `0b093540…5ec2`，不發布。
- PIE、RELRO、BIND_NOW、stack protector、FORTIFY、non-executable stack 都 PASS。Bionic 的 FORTIFY 符號是 `__memchr_chk __ppoll_chk __read_chk __strcpy_chk __strlen_chk __strrchr_chk __vsnprintf_chk __write_chk`。
- `readlink /proc/<T>/exe` 對 Termux 原生程序可行。這是交接裡尚未實測的一點。

## 審查（唯讀 workflow：opus 審 f8d6.c、sonnet 審 build-f8d6.sh，major 項目另由 opus 反證）

| 嚴重度 | 位置 | 問題 | 反證 | 修法（一行） |
|---|---|---|---|---|
| **major→手機實證** | `f8d6.c:66` `peer_tracer()`（呼叫點 `:84`、`:90`；`f8d4.c:59` 也一樣） | 用 `strstr(sb,"TracerPid:")` 找欄位，沒有錨定行首。`/proc/<pid>/status` 第一行是 `Name:\t<comm>`，同 UID 的程序可以用 `prctl(PR_SET_NAME)` 把 comm 設成 `TracerPid:<任一活著的 proot-fast8 pid>`（15 字元），`strstr` 會先命中 Name 行。`client` 端 `f8c3.c:17` 用的是逐行 `strncmp`，兩邊解析方式不一致。 | 未被推翻。反證者認為嚴重度可降：同 UID 的程序本來就能直接執行 proot-fast8，所以沒有權限提升；影響在於身分閘「只接受 guest 呼叫者」的保證被打破。 | `strstr(sb,"\nTracerPid:")`，偏移改為 11 |
| major | `build-f8d6.sh:26-42` | 結束碼會 fail-open：`{ … } \| tee` 在 subshell 裡執行，`fail` 變數帶不回父 shell；最後的閘門只檢查有沒有 `^FAIL` 行。報告如果被截斷，例如 ENOSPC 或輸出接到 `\| head`，就會 exit 0。 | 未被推翻 | 改成要求 6 個 `^PASS` 且沒有 `^FAIL`；並加上 `set -o pipefail` |
| minor | `f8d6.c:85` 對 `:87-90` | exe 允許清單只在讀 cmdline／environ 之前驗一次，重驗只看 TracerPid，留有 pid 重用的窗口。 | 未驗證（minor） | 把 exe 檢查移到讀完之後、重驗之前 |
| minor | `build-f8d6.sh:16`、`:10`、`:13` | 允許清單項目沒有檢查是不是一般檔案、有沒有空項目；HOSTENV 也沒檢查是否為絕對路徑。 | 未驗證（minor） | 見 workflow 輸出 |
| ~~major~~ | `build-f8d6.sh:37` | 「Bionic 上 FORTIFY 檢查可能誤判 FAIL」 | **已推翻**：`f8d6.c:204` 的 `strcpy(a.sun_path,sp)` 一定會留下 `__strcpy_chk`。手機實建也是 PASS，而且有這個符號。 | — |

### 手機實證：comm 可以偽造 TracerPid 欄位

```
prctl(PR_SET_NAME, "TracerPid:12345") 之後讀 /proc/self/status：
第一行 = 'Name:\tTracerPid:12345'
strstr 第一次命中的就是這一行，atoi 讀出 12345
```

kernel 不會跳脫 comm 裡的 `:` 與數字，反證者的這個前提已在手機上確認。這次沒有用真的 daemon 去試繞過：daemon 沒有啟動，第 1 步也不授權這麼做。

## 結論

- f8d6 在手機上可以用發行旗標建置，6 項加固檢查全部通過，允許清單的路徑取法也可行。
- **部署前要先修 `f8d6.c:66`**（身分閘解析）與 `build-f8d6.sh` 的 fail-open 結束碼。修完要重建、重新做 readelf 檢查，雲端的語意與 fuzz 也要重跑。`f8d4` 有同一個解析缺陷，它只用於實驗，不部署。
