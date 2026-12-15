#!/data/data/com.termux/files/usr/bin/bash
# Android starter kit: one command in Termux sets up an Ubuntu 24.04 desktop (XFCE + Termux:X11),
# Traditional Chinese input (fcitx5-chewing), everyday CLI tools, Claude Code and Codex CLI.
#
#   curl -fsSL https://github.com/waydefu/GPU/releases/download/android-starter-v1/install.sh | bash
#
# Safe to run again: finished steps are skipped or repeated harmlessly.
# It never logs in to anything: Claude and Codex each need the user's own account afterwards.
#
# Options (for testing): --print-ubuntu-stage  print the script that runs inside Ubuntu, then exit
#                        --help                 show this header
# Everything sits inside main() so that `curl ... | bash` has read the whole file before any step runs.

KIT_VERSION=1
# A container of its own: a user's existing "ubuntu" container is never touched.
DISTRO=starter-ubuntu
IMAGE=ubuntu:24.04

ubuntu_stage() {
cat <<'UBUNTU_STAGE'
#!/bin/bash
# Runs as root inside the Ubuntu container (proot-distro on the phone, or a plain ubuntu:24.04 container in CI).
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
step() { printf '\n==> %s\n' "$*"; }

step "設定時區（台北）與語系（繁體中文）"
ln -sf /usr/share/zoneinfo/Asia/Taipei /etc/localtime
echo Asia/Taipei > /etc/timezone

# The Docker ubuntu image (what proot-distro installs) is minimized and drops every translation,
# which leaves the desktop in English. Keep translations for the packages installed from here on.
if [ -f /etc/dpkg/dpkg.cfg.d/excludes ]; then
    sed -i '\#/usr/share/locale/#d' /etc/dpkg/dpkg.cfg.d/excludes
fi

step "更新 Ubuntu 套件清單"
# A previous run cut off while dpkg was unpacking (phone asleep, Android killing processes) leaves
# dpkg half-done, and apt then refuses every command until it is finished.
# dpkg fails here when a cut-off package still lacks a dependency; apt-get -f install below fetches it.
dpkg --configure -a --force-confdef --force-confold || true
apt-get update
apt-get -y -f -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold install
apt-get -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold upgrade

step "安裝桌面、中文字型與輸入法、常用工具（第一次約 1–2 GB，視網速要 10–30 分鐘）"
apt-get install -y --no-install-recommends \
    tzdata locales sudo ca-certificates curl wget gnupg \
    dbus-x11 at-spi2-core \
    xfce4 xfce4-terminal xfce4-notifyd xfce4-whiskermenu-plugin xfce4-pulseaudio-plugin \
    xfce4-taskmanager thunar-archive-plugin mousepad ristretto \
    adwaita-icon-theme elementary-xfce-icon-theme librsvg2-common \
    fonts-noto-cjk fonts-noto-color-emoji \
    fcitx5 fcitx5-chewing fcitx5-frontend-gtk3 fcitx5-frontend-gtk4 fcitx5-frontend-qt5 fcitx5-config-qt \
    git gh openssh-client jq ripgrep fd-find htop tmux nano less file tree unzip zip xz-utils \
    python3 python3-pip python3-venv build-essential \
    nodejs npm pulseaudio-utils

step "產生繁體中文語系"
locale-gen zh_TW.UTF-8 en_US.UTF-8
update-locale LANG=zh_TW.UTF-8

cat > /etc/profile.d/android-starter.sh <<'PROFILE'
# Written by the Android starter kit.
export LANG=zh_TW.UTF-8
export PATH="$HOME/.local/bin:$PATH"
# Sound goes through PulseAudio in Termux (started by the `desktop` command).
export PULSE_SERVER=127.0.0.1
# Chinese input: fcitx5 with Chewing (新酷音). Ctrl+Space switches input methods.
export XMODIFIERS=@im=fcitx GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx
PROFILE
grep -q android-starter /root/.bashrc 2>/dev/null || cat >> /root/.bashrc <<'BASHRC'
# Android starter kit
[ -f /etc/profile.d/android-starter.sh ] && . /etc/profile.d/android-starter.sh
BASHRC

# fdfind is Ubuntu's name for fd.
ln -sf /usr/bin/fdfind /usr/local/bin/fd

# Chewing as the second input method so Ctrl+Space toggles it on first use.
mkdir -p /root/.config/fcitx5
[ -f /root/.config/fcitx5/profile ] || cat > /root/.config/fcitx5/profile <<'FCITX'
[Groups/0]
Name=預設
Default Layout=us
DefaultIM=chewing

[Groups/0/Items/0]
Name=keyboard-us
Layout=

[Groups/0/Items/1]
Name=chewing
Layout=

[GroupOrder]
0=預設
FCITX

cat > /usr/local/bin/android-starter-session <<'SESSION'
#!/bin/bash
# Starts XFCE on the Termux:X11 display. Called by the `desktop` command in Termux.
. /etc/profile.d/android-starter.sh
export DISPLAY="${DISPLAY:-:0}"
if pgrep -x xfce4-session >/dev/null 2>&1; then
    echo "桌面已經在跑了。" >&2
    exit 0
fi
export XDG_RUNTIME_DIR=/tmp/runtime-root
mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR"
exec dbus-launch --exit-with-session /bin/bash -c 'fcitx5 -d >/tmp/fcitx5.log 2>&1; exec xfce4-session'
SESSION
chmod 755 /usr/local/bin/android-starter-session

step "安裝 Claude Code（Anthropic 官方安裝程式）"
export PATH="/root/.local/bin:$PATH"
if command -v claude >/dev/null 2>&1; then
    echo "已安裝：$(claude --version 2>/dev/null)"
else
    curl -fsSL https://claude.ai/install.sh | bash
fi
claude --version

step "安裝 Codex CLI（OpenAI 官方 npm 套件）"
npm install -g @openai/codex
codex --version

step "安裝通用技能包 agent-skills（Claude Code 外掛，可略過）"
if claude plugin marketplace add waydefu/agent-skills </dev/null \
    && claude plugin install agent-skills@waydefu-agent-skills </dev/null; then
    echo "agent-skills 已安裝"
else
    echo "agent-skills 這次沒裝成（不影響其他功能，之後可照說明手動裝）"
fi

step "寫入 AI 助手的基本規則（繁體中文、白話、危險操作先問）"
write_rules() {
    local dest=$1
    mkdir -p "$(dirname "$dest")"
    if [ -e "$dest" ]; then
        echo "已經有 $dest，保留原檔不覆寫。"
        return 0
    fi
    cat > "$dest" <<'RULES'
<!-- android-starter-rules v1: 可以自由修改這個檔案 -->
# 給 AI 助手的基本規則

## 語言與說明方式
- 一律用繁體中文（台灣用語）回覆。指令、程式碼、檔名、錯誤訊息保留原文。
- 先用一般人聽得懂的話講結論，再補技術細節。專有名詞第一次出現時用一句話解釋。
- 需要我動手時，給完整、可以直接複製執行的指令，一次一條，並說明它會做什麼。

## 安全
- 刪除檔案、覆寫資料、改系統設定、花錢、對外發送內容（推送、發文、寄信）之前，先說清楚會發生什麼，等我同意。
- 不要把密碼、金鑰、登入憑證寫進檔案、程式碼或指令；不要上傳到任何地方。
- 不確定的事先查官方文件，不要猜；做不到或失敗就照實說。

## 這台手機的環境
- 這是 Android 手機上的 Termux + Ubuntu（proot-distro）。沒有 systemd，`systemctl` 不能用；有些系統層警告可以忽略，以程式有沒有在跑為準。
- 記憶體與電量有限：不要一次開太多重的工作。
RULES
}
write_rules /root/.claude/CLAUDE.md
write_rules /root/.codex/AGENTS.md

step "清理下載暫存"
apt-get clean
echo "Ubuntu 端完成。"
UBUNTU_STAGE
}

main() {
    case "${1:-}" in
        --print-ubuntu-stage) ubuntu_stage; return 0 ;;
        --help|-h) sed -n '2,12p' "$0" 2>/dev/null || echo "見 README"; return 0 ;;
    esac

    # Nothing below may read the rest of a piped script, and no step may wait for keyboard input.
    exec </dev/null
    set -euo pipefail

    local prefix=/data/data/com.termux/files/usr
    if [ "${PREFIX:-}" != "$prefix" ] || ! command -v pkg >/dev/null 2>&1; then
        echo "請在 Termux App 裡執行這個安裝程式（不是在 Ubuntu 裡，也不是電腦上）。" >&2
        return 1
    fi
    if [ "$(id -u)" = 0 ]; then
        echo "請用 Termux 的一般身分執行，不要用 root 或 su。" >&2
        return 1
    fi

    local log="$HOME/android-starter-install.log"
    exec > >(tee -a "$log") 2>&1
    echo "=== Android starter kit v$KIT_VERSION  $(date '+%F %T') ==="
    echo "完整紀錄存在 $log ，有問題把這個檔案給幫你裝的人看。"

    step() { printf '\n==> %s\n' "$*"; }
    export DEBIAN_FRONTEND=noninteractive
    local apt_keep=(-o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)

    step "1/5 更新 Termux 套件"
    # Finish a run that was cut off inside dpkg; apt-get -f install fetches what it still lacks.
    dpkg --configure -a --force-confdef --force-confold || true
    pkg update -y
    apt-get -y "${apt_keep[@]}" -f install
    apt-get -y "${apt_keep[@]}" full-upgrade

    step "2/5 安裝 Termux 端元件（Ubuntu 管理工具、X11 顯示、音訊）"
    pkg install -y x11-repo
    pkg install -y proot-distro termux-x11-nightly pulseaudio

    step "3/5 安裝 Ubuntu 24.04"
    local box="$prefix/var/lib/proot-distro/containers/$DISTRO"
    # The kit writes its own marker once `proot-distro install` has returned 0, and only this kit creates
    # a container with this name, so a container without the marker is this kit's own cut-off install.
    # The marker sits inside the rootfs: proot-distro backup/restore carry only manifest.json and rootfs.
    local done_mark="$box/rootfs/etc/android-starter-installed"
    if [ -e "$box" ] && [ ! -e "$done_mark" ]; then
        echo "上次安裝 Ubuntu 時被中斷，清掉沒裝完的部分後重裝。"
        proot-distro remove "$DISTRO"
    fi
    if [ -e "$done_mark" ]; then
        echo "已經裝好 Ubuntu（$DISTRO），沿用它。"
    else
        proot-distro install --name "$DISTRO" "$IMAGE"
        touch "$done_mark"
    fi

    step "4/5 在 Ubuntu 裡安裝桌面、中文輸入、常用工具、Claude Code、Codex"
    mkdir -p "$prefix/tmp"
    local stage="$prefix/tmp/android-starter-ubuntu.sh"
    ubuntu_stage > "$stage"
    proot-distro login "$DISTRO" --shared-tmp -- /bin/bash /tmp/android-starter-ubuntu.sh
    rm -f "$stage"

    step "5/5 建立啟動指令與桌面小工具捷徑"
    cat > "$prefix/bin/desktop" <<'DESKTOP'
#!/data/data/com.termux/files/usr/bin/bash
# Android starter kit: start (or show) the Ubuntu desktop in Termux:X11.
termux-wake-lock >/dev/null 2>&1 || true
if ! pulseaudio --check >/dev/null 2>&1; then
    pulseaudio --start --exit-idle-time=-1 \
        --load="module-native-protocol-tcp auth-ip-acl=127.0.0.1 auth-anonymous=1" >/dev/null 2>&1 || true
fi
show() { am start --user 0 -n com.termux.x11/com.termux.x11.MainActivity >/dev/null 2>&1; }
if ! pgrep -f 'termux-x11.*:0' >/dev/null 2>&1; then
    rm -f "$TMPDIR/.X0-lock" "$TMPDIR/.X11-unix/X0"
    termux-x11 :0 >/dev/null 2>&1 &
    sleep 2
fi
if pgrep -f xfce4-session >/dev/null 2>&1; then
    show
    exit 0
fi
( sleep 4; show ) &
echo "桌面啟動中，會自動切到 Termux:X11。要關掉桌面：回到 Termux 輸入 desktop-stop"
exec proot-distro login starter-ubuntu --shared-tmp -- /usr/local/bin/android-starter-session
DESKTOP
    cat > "$prefix/bin/desktop-stop" <<'STOP'
#!/data/data/com.termux/files/usr/bin/bash
# Android starter kit: close the Ubuntu desktop and the Termux:X11 display.
proot-distro login starter-ubuntu --shared-tmp -- /bin/bash -c 'pkill -TERM -x xfce4-session 2>/dev/null; pkill -TERM -x fcitx5 2>/dev/null; true' >/dev/null 2>&1
sleep 2
pkill -f 'termux-x11.*:0' 2>/dev/null || true
rm -f "$TMPDIR/.X0-lock" "$TMPDIR/.X11-unix/X0"
termux-wake-unlock >/dev/null 2>&1 || true
echo "桌面已關閉。"
STOP
    cat > "$prefix/bin/ubuntu" <<'UBU'
#!/data/data/com.termux/files/usr/bin/bash
# Android starter kit: open an Ubuntu shell (claude, codex, git ... live here).
exec proot-distro login starter-ubuntu --shared-tmp "$@"
UBU
    chmod 755 "$prefix/bin/desktop" "$prefix/bin/desktop-stop" "$prefix/bin/ubuntu"

    # Home-screen buttons for the optional Termux:Widget app.
    mkdir -p "$HOME/.shortcuts"
    printf '#!/data/data/com.termux/files/usr/bin/bash\nexec desktop\n' > "$HOME/.shortcuts/啟動桌面"
    printf '#!/data/data/com.termux/files/usr/bin/bash\nexec desktop-stop\n' > "$HOME/.shortcuts/關閉桌面"
    chmod 755 "$HOME/.shortcuts/啟動桌面" "$HOME/.shortcuts/關閉桌面"

    cat <<'DONE'

==========================================
 安裝完成！
==========================================
 desktop        開啟 Ubuntu 桌面（要先裝好 Termux:X11 App）
 desktop-stop   關閉桌面
 ubuntu         進入 Ubuntu 文字介面

 第一次使用 AI 助手（各用自己的帳號登入）：
   1. 輸入 ubuntu
   2. Claude：輸入 claude，照畫面指示登入
   3. Codex（GPT）：輸入 codex login --device-auth，照畫面指示登入
 登入網址可以複製到手機瀏覽器開，完成後把代碼貼回來。
DONE
}

main "$@"
