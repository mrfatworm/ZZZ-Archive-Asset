---
name: redeem-codes
description: 新增、更新或清理 ZZZ Archive App 的兌換碼清單 Api/RedeemCodes.json。使用者貼上官方公告、直播序號、社群貼文或只給一串序號時使用，把內容轉成正確的 JSON、驗證、commit 到 dev，再視情況同步到 main。Trigger on 兌換碼, 序號, 新增兌換碼, 直播碼, redeem code, RedeemCodes.json, 引き換えコード, or a pasted announcement that contains a code — even if the user only pastes the text without saying what to do.
---

# 兌換碼清單（Api/RedeemCodes.json）

ZZZ Archive App 的「兌換碼」Tab 讀的就是這個檔案。App 會：

- 顯示兌換碼、獎勵、伺服器限制、截止時間，提供「複製」和「前往兌換」（App 自己組
  `https://zenless.hoyoverse.com/redemption?code=…`）。
- **自動隱藏已過期的碼**，所以過期不用急著刪。
- **默默丟掉格式錯的那一筆**，不會報錯 — 所以寫錯等於使用者看不到，一定要跑驗證。

分支對應：`dev` 給 Dev 版 App，`main` 給正式版。App 從 `raw.githubusercontent.com` 讀這個檔案
（不是 jsDelivr），push 後最多 5 分鐘就會更新，不需要也不會 purge。

**push 會發推播。** `.github/workflows/Purge jsDelivr.yml` 的 notify job 會等 raw 上出現新碼後，
把這次 push 新增、且還沒過期的碼推播給有開通知的使用者：
push 到 `dev` 只推給 Dev 版，push 到 `main` 推給**所有正式版使用者**。只改既有的碼（例如補截止時間）
或刪除過期碼不會推播。所以 push 前要確認新增的碼是對的，推到 `main` 前更要再確認一次。

## 格式

```json
{
  "redeem_codes": [
    {
      "code": "3BRINGER1202",
      "type": "limited",
      "rewards": [{ "id": "polychrome", "count": 120 }],
      "servers": ["asia"],
      "expires_at": "2026-12-02T23:59:00+08:00",
      "added_at": "2026-12-02T15:00:00+08:00"
    }
  ]
}
```

| 欄位 | 必填 | 規則 |
|---|---|---|
| `code` | ✅ | 只能是大寫英文和數字，4–32 字。公告裡的小寫一律轉大寫。 |
| `added_at` | ✅ | 新增的當下時間，ISO 8601 **一定要有時區**，用 `+08:00`。 |
| `type` | | `limited` 或 `permanent`，省略視為 `permanent`。有 `expires_at` 就一定是 `limited`。 |
| `expires_at` | | 截止時間，ISO 8601 **一定要有時區**。不知道就省略。 |
| `rewards` | | 不知道內容就**整個省略**，不要猜。 |
| `servers` | | 只限部分伺服器時才填；全伺服器通用就省略。 |

不要加其他欄位，尤其**不要放任何網址** — App 只吃兌換碼，網址自己組，這是刻意的安全設計。

### rewards 的 id

只有下面這些 id App 認得，認不得的會被 App 丟掉、驗證也會報錯：

| id | 繁中 | 简中 | English | 日本語 |
|---|---|---|---|---|
| `polychrome` | 菲林 | 菲林 | Polychrome | ポリクローム |
| `dennies` | 丁尼 | 丁尼 | Dennies | ディニー |
| `official_investigator_log` | 正式調查員紀錄 | 正式调查员记录 | Official Investigator Log | 正式調査員の記録 |
| `senior_investigator_log` | 資深調查員紀錄 | 资深调查员记录 | Senior Investigator Log | ベテラン調査員の記録 |
| `w_engine_power_supply` | 變頻音擎電源 | 变频音擎电源 | W-Engine Power Supply | 周波数変換型音動機電源 |
| `w_engine_energy_module` | 音擎能源模組 | 音擎能源模块 | W-Engine Energy Module | 音動機用エネルギーモジュール |
| `bangboo_algorithm_module` | 邦布演算法模組 | 邦布算法模块 | Bangboo Algorithm Module | ボンプ用アルゴリズムモジュール |

同一系列的道具名稱很像，對照時看清楚等級：調查員紀錄分見習／正式／資深三級，
音擎能源分音擎蓄電池／變頻音擎電源／音擎能源模組三級。表上沒有的等級（例如見習調查員紀錄）就略過。

公告裡有不在表上的獎勵（例如其他養成材料），**只寫認得的那幾項**，並告訴使用者哪些被略過；
如果想讓 App 也能顯示，要先在 App 的 `RedeemRewardItem`（`feature/redeem/model/RedeemCode.kt`）
加 id 和四語系字串，再更新這張表和 `scripts/validate_redeem_codes.py` 的 `KNOWN_REWARD_IDS`。

### servers

| 值 | 公告可能的寫法 | 伺服器時區 |
|---|---|---|
| `asia` | Asia、亞服、亞洲服、アジア | UTC+8 |
| `tw_hk_mo` | TW/HK/MO、港澳台、台港澳 | UTC+8 |
| `america` | America、美服、北美 | UTC−5 |
| `europe` | Europe、歐服 | UTC+1 |

## 從公告判斷

- **截止時間**：
  - 公告寫的通常是伺服器時間。只限單一伺服器時，用那個伺服器的時區（見上表）。
  - 沒寫伺服器、或寫的是台灣時間，用 `+08:00`，並在回報時說明這是假設。
  - 只有日期沒有時間（「12/2 截止」），用當天 `23:59:00`。
  - 沒寫年份，取「今天之後最近的那個日期」。
- **限時或永久**：
  - 有截止時間 → `limited`。
  - 直播碼（前瞻直播、特別節目、生放送、Livestream）沒寫截止時間 → 仍是 `limited`，省略 `expires_at`；
    這類碼通常一天內就失效。
  - 判斷不出來 → **問使用者**，不要猜。
- **其他條件**（例如「繩網等級 5 級以上」）：App 沒有欄位放，不用寫進 JSON。

## 流程

1. **準備分支**：在 repo 根目錄，切到 `dev` 並更新到最新：
   `git switch dev && git pull --ff-only`。工作區有其他未 commit 的修改就先停下來問使用者。
2. **編輯 `Api/RedeemCodes.json`**：
   - 檔案不存在就建立 `{"redeem_codes": []}`。
   - 新的放在陣列**最前面**。同一個 `code` 已存在就更新那一筆，不要重複新增。
   - 保持 2 空格縮排、UTF-8，中文不要轉成 `\uXXXX`。
   - `added_at` 用當下時間：`TZ=Asia/Taipei date +%Y-%m-%dT%H:%M:%S+08:00`。
3. **順手清理**：刪掉**過期超過 7 天**的碼（驗證會用 NOTE 列出），並在回報中列出刪了哪些。
4. **驗證**：`python3 -I .claude/skills/redeem-codes/scripts/validate_redeem_codes.py`。
   有 ERROR 就修到沒有為止；WARN 要跟使用者說明。
5. **給使用者確認**：列出新增/更新/刪除的每一筆（兌換碼、獎勵、伺服器、截止時間，以及你做了哪些假設），
   附上 `git diff`。
6. **commit**：訊息照這個 repo 的習慣用中文，例如 `新增兌換碼 3BRINGER1202`；
   多筆就 `新增兌換碼 AAAA、BBBB`，清理用 `移除過期兌換碼 …`。
7. **push dev**：使用者確認後才 `git push origin dev`。push 完 Dev 版 App 就看得到。
8. **同步到 main（正式版）**：兌換碼有時效，通常要馬上上正式版，但要先問使用者。
   - 先看 `git log --oneline main..dev`：
     - 只有剛剛這個兌換碼 commit → `git switch main && git pull --ff-only && git merge --ff-only dev`。
     - 還有其他沒上線的內容（新代理人等）→ **不要整包 merge**，改用
       `git switch main && git pull --ff-only && git cherry-pick <剛剛的 commit>`。
   - 使用者確認後 `git push origin main`，最後切回 `dev`。

## 不要做的事

- 不要猜獎勵內容、截止時間或伺服器 — 不確定就省略或問使用者。
- 不要因為碼過期就急著刪（App 會自己隱藏），只清理過期超過 7 天的。
- 沒有使用者確認不要 push，也不要 force push。
