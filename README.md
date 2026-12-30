## ZZZ Archive database

This resource uses material from the Zenless Zone Zero Wiki at Fandom and is licensed under the Creative Commons Attribution-Share Alike License.

## Branch Rule

- dev: 測試版的主分支
- main: 上線正式版本
- f/*: 個人工作分支，例如更新青衣資料：f/qing_yi，此分支命名能看懂就行，最後後合併到 dev 後都會刪掉

main 與 dev 分支請發 PR (Pull Request) 指派 mrfatworm Review，勿直接推送與合併

## 發布

push 到 `main` 或 `dev` 後，`.github/workflows/Sync R2.yml` 會把 `Api/` 和 `Asset/` 上傳到 Cloudflare R2：

- `main` → `https://assets.zzz-archive.com/Live/`，正式版 App
- `dev` → `https://assets.zzz-archive.com/Dev/`，Dev 版 App

JSON 不快取，推上去就生效。圖片快取 1 天，用同檔名換圖時最多要等 1 天才會更新。
改用 R2 之前發行的 App 仍從 jsDelivr 讀取，所以 `Purge jsDelivr.yml` 要保留。
