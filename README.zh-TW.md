[English](README.md)

# Contest Setting Tool

用 [TMT](https://github.com/Task-Management-Tools/tmt-cli) 出競賽題目，
用 Docker 裡的 [CMS](https://github.com/cms-dev/cms) 評測。

## 運作方式

出題者在本機的 `problem/<code>` 分支上用 TMT 出題，再開 pull request 合併到
`contest/<name>` 分支。主辦方在 `main` 上維護腳本與 Docker 工具，在
`contest/<name>` 上維護 `contest.yaml`，也可以選擇架一套測試用 CMS，自動匯入推送上來的題目。比賽當天，評測機從 `contest/<name>` 直接 `git clone` 後執行 CMS，執行期間不需要連上
GitHub。

- `main` — 工具（腳本、Docker 檔案、workflow）。出題者不會修改它。
- `problem/<code>` — 一題一個分支；分支上只有 `problems/<code>/` 會變動。
- `contest/<name>` — 一場比賽一個分支；放 `contest.yaml` 和合併進來的題目。

詳細文件在
[wiki](https://github.com/willyistaken/Contest-Setting-Tool/wiki)。用這個 template
建立的儲存庫不會複製 wiki，請到原處閱讀。

## 1. 儲存庫（主辦方）

1. **Use this template** → **Create a new repository**。設為 **Private**。
   只加入信任的人。

2. 讓它指向自己。在 `main` 上，把下列檔案中的 `willyistaken/Contest-Setting-Tool`
   換成你的 `OWNER/REPO`：
   - `.github/workflows/problem-push.yml`（`uses:` 那一行）
   - `.github/workflows/problem-testing.yml`（`EXPECTED:`）

   並把 `.github/CODEOWNERS` 中的 `@willyistaken` 換成你們的維護者。Commit 並
   push。

3. GitHub → **Settings → Actions → General** → 把 workflow token 設為唯讀。

4. 建立比賽分支。

   ```sh
   git switch -c contest/final main
   cp templates/contest.yaml contest.yaml
   nano contest.yaml   # name: final, timezone, times, languages
   git add contest.yaml
   git commit -m "Create contest final"
   git push -u origin contest/final
   ```

5. 選用：GitHub → **Settings → General → Default branch** → `contest/final`，
   讓 pull request 以它為目標。

備註：

- 不假設有分支保護（免費私有儲存庫）。加強防護：
  [Repository settings](https://github.com/willyistaken/Contest-Setting-Tool/wiki/GitHub-and-testing-runner#repository-settings)。

## 2. 題目（出題者）

1. 安裝一次 TMT：[指南](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Problem-setting#local-tmt-for-problem-setters)。

2. 出題。題目代號用小寫。

   ```sh
   git switch main && git pull
   git switch -c problem/graph
   mkdir -p problems
   cp -R examples/aplusb problems/graph
   cd problems/graph
   nano problem.yaml   # short_name: graph
   tmt gen
   tmt verify
   ```

3. Push。

   ```sh
   git add .
   git commit -m "Add graph"
   git push -u origin problem/graph
   ```

4. 開 pull request `problem/graph` → `contest/final`。檢查通過後合併。

5. 主辦方：在 `contest.yaml` 的 `problems` 下加入 `graph`，直接 commit 到
   `contest/final`。

備註：

- 題目分支要從 `main` 開，不是從比賽分支。
- 複製最接近你題型的範例：`examples/aplusb`（batch）、`checker`（自訂 checker）、
  `withgrader`（函式 + grader）、`communication`（互動題）、`outputonly`。題目代號不要叫 `grader`。
- 檢查上限為 8 GB、4096 個 process、4 顆 CPU、30 分鐘。錯誤中出現 `CST_CHECK_*`
  表示超過上限。
- 用 TMT 出題：[TMT 指南](https://github.com/Task-Management-Tools/tmt-cli/blob/36ca7b8d8471e1337c26fe1a8e321fec3e6c0e6a/README.md)、
  [problem.yaml 說明](https://github.com/Task-Management-Tools/tmt-cli/blob/36ca7b8d8471e1337c26fe1a8e321fec3e6c0e6a/docs/problem-yaml.md)。
- 更多：[Problem setting](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Problem-setting)。

## 3. 測試用 CMS（選用）

出題者在比賽前於此試題。它和評測機是兩套獨立的安裝：各有自己的 clone 和
`system/.env`。盡量用另一台機器。若在同一台機器上，不要同時執行兩套。

需要 x86-64 Linux，具備 cgroup v2、Docker、Compose v2、Git 和 Python 3.11 以上。

1. 取得工具。

   ```sh
   sudo git clone -b main <your-repo-url> /srv/cst
   sudo chown -R "$USER" /srv/cst
   cd /srv/cst
   ```

2. 設定。在 `system/.env` 中設定：
   - `CST_ENV=testing`
   - `DATABASE_URL`：把 `CHANGE_ME` 換成新密碼
   - `WEB_SECRET`：`openssl rand -hex 16` 的輸出
   - `ADMIN_PASSWORD`

   ```sh
   cp system/.env.example system/.env
   chmod 600 system/.env
   nano system/.env
   ```

3. 建置並啟動。

   ```sh
   docker build --target build -t cst-build:local system/docker
   system/scripts/up.sh
   system/tests/check_sandbox.sh
   ```

4. 試用。

   ```sh
   system/scripts/import_problem.sh examples/aplusb
   ```

   開啟 <http://localhost:8080/>。管理介面：<http://localhost:8080/admin/>，使用者
   `admin`。

5. 手動匯入出題者的題目。

   ```sh
   git clone -b problem/graph <your-repo-url> /tmp/graph
   /srv/cst/system/scripts/import_problem.sh /tmp/graph/problems/graph
   ```

完成。步驟 6–8 讓每次 push 到 `problem/<code>` 都自動匯入。

6. 準備主機（使用者同上）。

   ```sh
   sudo apt install python3 python3-yaml
   sudo usermod -aG docker "$USER"   # then log out and back in
   echo "f /run/lock/cst-testing-import.lock 0600 $USER $USER -" | sudo tee /etc/tmpfiles.d/cst.conf
   sudo systemd-tmpfiles --create
   ```

7. 新增 runner。GitHub → **Settings → Actions → Runners → New self-hosted
   runner → Linux**。執行畫面上的下載指令，然後：

   ```sh
   ./config.sh --url https://github.com/OWNER/REPO --token <TOKEN> --labels cst-testing --name testing
   echo 'COMPOSE_ENV_FILES=/srv/cst/system/.env' >> .env
   sudo ./svc.sh install "$USER"
   sudo ./svc.sh start
   ```

8. 測試。Push 到某個 `problem/<code>` 分支，看 **Actions** 分頁，再到
   <http://localhost:8080/> 確認。

備註：

- 沒有 runner？推送題目後 Actions 裡會留下一個等待中的 `import` job。無害。
- `main` 有更新？`git -C /srv/cst pull`，然後重做步驟 3。
- 停止：`docker compose -p cst-testing down`（資料會保留）。
- HTTPS 與其他：[Testing runner](https://github.com/willyistaken/Contest-Setting-Tool/wiki/GitHub-and-testing-runner#testing-runner)、
  [nginx and TLS](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS)。

## 4. 比賽當天（主辦方）

評測機：x86-64 Linux，具備 cgroup v2、Docker、Compose v2、Git 和 Python 3.11 以上。
Clone 之後不需要 GitHub。

1. 取得比賽內容。

   ```sh
   git clone -b contest/final <your-repo-url> contest
   cd contest
   ```

2. 設定。在 `system/.env` 中設定：
   - `CST_ENV=production`
   - `DATABASE_URL`：把 `CHANGE_ME` 換成新密碼
   - `WEB_SECRET`：`openssl rand -hex 16` 的輸出
   - `ADMIN_PASSWORD`

   ```sh
   cp system/.env.example system/.env
   chmod 600 system/.env
   nano system/.env
   ```

3. 建置並啟動。

   ```sh
   docker build --target build -t cst-build:local system/docker
   system/scripts/up.sh
   system/tests/check_sandbox.sh
   ```

4. 匯入。

   ```sh
   system/scripts/check_contest.sh
   system/scripts/import_contest.sh
   ```

   開啟 <http://localhost:8081/>。管理介面：<http://localhost:8081/admin/>，使用者
   `admin`。

5. `contest/final` 有變更後更新。

   ```sh
   git pull --ff-only
   system/scripts/update_contest.sh                 # everything
   system/scripts/update_contest.sh --task graph    # one task
   ```

備註：

- 多台機器？[Multiple machines](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Multiple-machines)。
- `git pull` 後 `system/` 有變動？再執行一次 `system/scripts/up.sh`。比賽中不要做。
- 只監聽 `127.0.0.1`。對外開放前請先看：
  [exposure](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS#exposure)。
- 沒有網路？[Offline deployment](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Offline-deployment)。
- HTTPS、計時、移除題目：[nginx and TLS](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS)、
  [Contest operations](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Contest-operations)。

## 5. 更新 template（主辦方）

1. 把這個 template 的較新工具拉進新分支。

   ```sh
   system/scripts/update_template.sh https://github.com/willyistaken/Contest-Setting-Tool <OLD_SHA> <NEW_SHA>
   ```

2. 檢視、commit、合併到 `main`。

備註：

- 不會動到 `problems/` 或 `contest.yaml`。如何找 SHA：
  [Updating the template](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Updating-the-template)。
