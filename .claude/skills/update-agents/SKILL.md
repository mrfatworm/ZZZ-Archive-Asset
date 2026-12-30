---
name: update-agents
description: 新增或更新 ZZZ Archive App 的代理人（角色）資料與圖片：Api/Agent/List.json、立繪、頭像、影畫、音擎圖、陣營圖示、養成素材。每次絕區零版本更新、有新角色、新皮膚（時裝）、新陣營，或要補圖、換圖時使用；從 Fandom Wiki 查資料、下載原圖、轉 WebP、裁頭像、驗證。Trigger on 新增代理人, 新增角色, 更新角色, 版本更新, 3.x 版本內容, 補影畫, 新皮膚, 時裝, 立繪, 頭像, new agent, new outfit, or a zenless-zone-zero.fandom.com agent link — even if the user only gives a character name or a wiki URL.
---

# 更新代理人（角色）

一個代理人 = `Api/Agent/List.json` 的一筆資料 + `Asset/` 裡用**同一個 id** 命名的一組圖片。
App 只靠 id 組網址，不會檢查檔案在不在，所以少一張圖使用者就會看到破圖 — 圖片和 JSON 要一起上。

查資料、下載、轉檔、裁切、驗證都交給腳本，一次處理一個角色：

```bash
S=.claude/skills/update-agents/scripts/agent_assets.py
python3 -I $S info "Severian Lowell"      # wiki 頁面標題，不是中文名
```

需要 Pillow、`cwebp`、`gif2webp`（`brew install webp`）。

## 流程

1. **準備分支**：切到 `dev`，`git fetch` 後確認沒有落後 `origin/dev`。工作區有別人未 commit 的修改就先問使用者。
   main 比 dev 多出 commit 時，先看 `git diff --stat dev...origin/main`：沒有輸出就代表只是 merge 或
   已還原的測試，不需要同步；有內容才 `git merge origin/main`。不要 rebase，dev 已經推送過。
2. **查資料**：`info "<頁面>"`。wiki 頁面標題通常是英文全名；不確定就用使用者給的連結。
   逐項看輸出，出現 `NOT FOUND`、`MISSING`、`NEW`、`CHECK`、`DIFFERENT`、`CHOOSE` 都要處理（見下面兩節）。
3. **下載圖片**：先告訴使用者來源、張數和大小（`info` 最後一行）並取得同意；使用者已經要你抓圖就不用再問。
   `fetch "<頁面>" --id <id>`。更新既有角色要加 `--overwrite`，先確認真的要換掉舊圖。
4. **裁頭像**：見「頭像」。
5. **編輯 List.json**：見「欄位」。新角色加在陣列最後，保持 2 空格縮排。
6. **驗證**：`check` 要 0 errors。再用 Read 打開頭像、立繪和影畫看一眼，確認沒有抓錯角色或皮膚。
7. **回報**：列出每個角色的欄位、圖片張數、查不到或自己假設的地方。使用者確認後才 commit，訊息用中文，
   例如 `新增克拉蕾、洛克茜、菲歐妮、賽維里安`。push 要另外取得同意；`dev` 給 Dev 版 App，`main` 給正式版。

## 欄位

| 欄位 | 規則 |
|---|---|
| `id` | 目前最大值 + 1。`info` 會給；出現 `CHECK` 時先到 List.json 確認不是舊角色；是舊角色就把頁面名和 id 加進腳本的 `KNOWN_IDS`。 |
| `name` | 遊戲內繁中名，**只寫名字不寫姓**（賽維里安，不是賽維里安・洛威爾）。`info` 給的是 wiki 用字，和遊戲不同時以遊戲為準。 |
| `is_highlight` | 首頁精選。**目前版本**的新角色 `true`，前一批改回 `false`；一次補好幾個版本時只有最新版本的是 `true`。 |
| `rarity` | S 級 5、A 級 4。 |
| `specialty` | `attack` `stun` `anomaly` `support` `defense` `rupture` `armorer` |
| `attribute` | `physical` `fire` `ice` `electric` `ether` `wind` `lumiflux`。變體屬性填**基礎屬性**（雅的烈霜 → `ice`、挽晝的 Genesis Flare → `fire`），App 不認得變體。腳本從技能晶片判斷，所以可以信。 |
| `faction_id` | 見「新素材、新陣營」。聯動角色沒有陣營，填 `0`（圖示是 Unknown Realm／未明界域）。 |
| `material` | 高維資料的圖片編號（150 起）。 |
| `weekly_material` | 惡名狩獵週本素材的圖片編號（100 起）。 |
| `portrait_count` | 立繪總張數，含預設立繪和皮膚；`fetch` 最後會印。 |

Fandom 是玩家編輯的，會有錯：簡的核心技素材 Fandom 寫 Falling Fist，遊戲和 HoYoWiki 都是 Destructive Advance（154）。
既有角色和 Fandom 不一致時 `info` 會印 `DIFFERENT`。不要直接改 List.json，先查 HoYoWiki 再問使用者。
`portrait_count` 不同通常是 wiki 多了後來推出的皮膚。

出現 App 沒有的特性或屬性時停下來告訴使用者，那要先改 App（`utils/AgentSpecialty.kt`、`utils/AgentAttribute.kt`）。

## 圖片

`fetch` 會照這張表處理。Fandom 的「See full size image」就是腳本抓的原圖。

| 檔案 | 來源 |
|---|---|
| `Asset/Agent/Portrait/<id>.webp` | `Agent <名稱> Portrait.png` |
| `Asset/Agent/Portrait/<id>-1.webp`、`-2`… | 其他型態，再來是皮膚：`Agent <名稱> <皮膚名> Portrait.png`。不一定有。 |
| `Asset/Agent/Mindscape/Partial/<id>.webp`、`Full/<id>.webp` | `Mindscape <名稱> Partial.png`、`Full.png` |
| `Asset/W-Engine/Match-Agent/<id>.webp` | 專屬音擎的 `W-Engine <音擎名> Signal Search.png`；早期和 A 級音擎沒有這張，改用 400x400 的 `W-Engine <音擎名>.png` |
| `Asset/Agent/Faction/Icon/<faction_id>.webp` | `Faction <陣營名> Icon.png`，只有新陣營才抓；之後換成 HoYoWiki 版 |
| `Asset/Material/<編號>.webp` | 素材動圖，只有新素材才抓。Fandom 還沒有 GIF 時改用 HoYoWiki |

- 立繪順序就是 App 圖庫的順序。預設順序不對時用 `--portraits 0,2,1` 指定 `info` 列出的編號，也可以用來略過某幾張。
- 角色剛實裝時 wiki 常缺影畫或音擎圖，`fetch` 會印 `MISSING` 並先處理其他圖。告訴使用者缺哪些，不要拿別的圖頂替。
- 有好幾套影畫的角色（佩洛伊斯分 Belle、Wise）會印 `CHOOSE`，問使用者用哪一套，再加 `--mindscape Belle`。既有的 56 用的是 Belle。
- `fetch` 印出 `NOTE … using HoYoWiki's` 時，素材圖會帶裝置外框，和既有素材（只有畫面內容）不一致。先用著並告訴使用者；
  Fandom 補上 GIF 後，刪掉那張 `Asset/Material/<編號>.webp`，再用 `fetch … --overwrite` 重抓。

### 新素材、新陣營

`info` 顯示 `NEW -> 編號` 時，**先**把名稱和編號加進腳本開頭的對照表（`FACTIONS`、`MATERIALS`、
`WEEKLY_MATERIALS`），再跑 `fetch`，圖片才會一起下載。

新陣營還有兩件事：

1. **換成 HoYoWiki 的圖示**：Fandom 只有 220x220，HoYoWiki 的（約 300x300）清楚很多。
   `faction "<英文陣營名>" --source hoyowiki` 會直接換掉，並印出四語系的官方名稱。HoYoWiki 還沒有時先留 Fandom 的。
2. **補 App 的陣營名稱**，否則會顯示「未知 ?」。App 在旁邊的 `ZZZ-Archive` repo，使用者同意後才改，並先讀它的 CLAUDE.md：
   - `composeApp/src/commonMain/kotlin/feature/agent/model/Faction.kt`：加 import 和 `<id> -> Res.string.<名稱>`。
   - `composeApp/src/commonMain/composeResources/{values,values-zh,values-zh-rCN,values-ja}/strings.xml`：
     四個檔案都加，用上面印出的官方名稱。
   - 跑 `./gradlew lintKotlin :composeApp:testAndroidHostTest :composeApp:compileTestKotlinIosSimulatorArm64`。

App 還會讀 `Asset/Agent/Faction/Thumbnail/<id>.webp`（陣營橫幅），wiki 沒有現成的圖，由使用者自己做。

### 頭像

`Asset/Agent/Profile/<id>.webp` 一律 384x384，從立繪裁臉。原尺寸裁切（不縮放）最清楚，也最接近既有的頭像。

1. `grid --id <id>` 產生帶座標格線的預覽，用 Read 打開。要用其他立繪就加 `--portrait 1`（對應 `<id>-1.webp`）。
2. 找到臉的中心，`crop --id <id> --x <左> --y <上>`。臉置中、眼睛在畫面中線或略低，頭頂可以稍微切到。
3. 用 Read 打開結果，和前一個角色的頭像比大小和位置，不對就調整再裁。臉太大或太小時用 `--size` 改變裁切範圍，
   腳本會縮放到 384。

多人一體的角色先問使用者用誰的臉（挽晝用 Eldreda，也就是 `--portrait 1`）。

不要用 wiki 的 `Agent <名稱> Icon.png` 當頭像：只有 283x307，比例和風格都跟其他人不一樣。
