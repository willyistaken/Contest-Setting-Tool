[English](README.md)

# Contest Setting Tool

一個 GitHub template，用
[TMT](https://github.com/Task-Management-Tools/tmt-cli) 準備程式競賽題目，並用
Docker 裡的 [CMS](https://github.com/cms-dev/cms) 評測。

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

## 1. 設定儲存庫（主辦方）

### 建立私有儲存庫

1. 點 **Use this template** → **Create a new repository**。
2. 設為 **Private**（裡面有尚未公開的題目）。
3. 只加入**信任的**協作者。

本指南假設使用免費的私有儲存庫，沒有分支保護，也就是任何有寫入權限的人都能推送到任何分支，並在測試主機上執行程式。付費方案或公開儲存庫若要加強防護，請見
[Repository settings](https://github.com/willyistaken/Contest-Setting-Tool/wiki/GitHub-and-testing-runner#repository-settings)。

### 讓儲存庫指向自己

在 `main` 上編輯以下檔案，然後 commit 並推送：

1. 在 `.github/CODEOWNERS` 中，把 `@willyistaken` 換成你們的維護者。（沒有分支保護時，這只會請他們審查。）
2. 在下面兩處把 `willyistaken/Contest-Setting-Tool` 換成你的 `OWNER/REPO`：
   - `.github/workflows/problem-push.yml` 的 `uses:` 那一行
   - `.github/workflows/problem-testing.yml` 的 `EXPECTED:`

   兩處都改成你的儲存庫之前，推送到 `problem/<code>` 會失敗，錯誤訊息會指出儲存庫名稱。

接著在 GitHub 開啟 **Settings → Actions → General**，把 workflow token 設為唯讀。

### 建立比賽分支（每場比賽一次）

```sh
git switch -c contest/final main
cp templates/contest.yaml contest.yaml
# Edit contest.yaml: set "name: final", timezone, contest times, and languages.
git add contest.yaml
git commit -m "Create contest final"
git push -u origin contest/final
```

**提示**：把 `contest/final` 設為預設分支（**Settings → General →
Default branch**）。之後新的 pull request 會以比賽分支為目標而不是 `main`，新 clone
下來也會直接 checkout 它。`main` 仍作為工具分支，新的 `problem/<code>` 分支也還是要從
`main` 開。

## 2. 出題與加入題目（出題者與主辦方）

詳情：[Problem setting](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Problem-setting)

### 出題者

先[安裝 TMT](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Problem-setting#local-tmt-for-problem-setters)（只需一次）。

每一題（題目代號用小寫，例如 `graph`）：

```sh
git switch main && git pull
git switch -c problem/graph
mkdir -p problems
cp -R examples/aplusb problems/graph
cd problems/graph
# Set "short_name: graph" in problem.yaml, then write the problem.
tmt gen
tmt verify
git add .
git commit -m "Add graph"
git push -u origin problem/graph
```

開一個從 `problem/graph` 到 `contest/final` 的 pull request，檢查通過後合併。

### 主辦方

在 `contest.yaml` 的 `problems` 下加入 `graph`，直接 commit 到
`contest/final`。CI 會拒絕來自其他分支的 `contest.yaml` 修改。

> **檢查限制**：自動題目檢查的上限是 8 GB 記憶體、4096 個 process、4 顆 CPU 和
> 30 分鐘。失敗訊息出現 `CST_CHECK_*` 表示超過了其中一項限制。

## 3. 測試用 CMS（選用）

出題者可以在比賽前在這裡試題。請使用和評測機不同的另一台機器：x86-64 Linux，具備
cgroup v2、Docker、Compose v2 和 Git。

1. 取得工具。

   ```sh
   sudo git clone -b main <your-repo-url> /srv/cst
   sudo chown -R "$USER" /srv/cst
   cd /srv/cst
   ```

2. 設定密碼。在 `system/.env` 中設定 `TESTING_PASSWORD` 和
   `TESTING_ADMIN_PASSWORD`（例如用 `openssl rand -hex 32`）。

   ```sh
   cp system/.env.example system/.env
   chmod 600 system/.env
   nano system/.env
   ```

3. 建置並啟動。

   ```sh
   docker build --target build -t cst-build:local system/docker
   docker build -t cst-cms:local system/docker
   docker compose -f system/compose.yaml --profile testing up -d --no-build --wait
   system/tests/check_sandbox.sh
   ```

4. 試用看看。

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

到這裡就完成了。步驟 6–8 讓每次推送到 `problem/<code>` 都自動匯入。

6. 準備主機（使用者同上）。

   ```sh
   sudo apt install python3 python3-yaml
   sudo usermod -aG docker "$USER"   # then log out and back in
   echo "f /run/lock/cst-testing-import.lock 0600 $USER $USER -" | sudo tee /etc/tmpfiles.d/cst.conf
   sudo systemd-tmpfiles --create
   ```

7. 新增 runner。GitHub → **Settings → Actions → Runners → New self-hosted
   runner → Linux**。執行畫面上顯示的下載指令，然後：

   ```sh
   ./config.sh --url https://github.com/OWNER/REPO --token <TOKEN> --labels cst-testing --name testing
   echo 'COMPOSE_ENV_FILES=/srv/cst/system/.env' >> .env
   sudo ./svc.sh install "$USER"
   sudo ./svc.sh start
   ```

8. 測試。推送到某個 `problem/<code>` 分支，觀察 **Actions** 分頁，再到
   <http://localhost:8080/> 確認。

備註：

- 沒有 runner？推送題目後 Actions 裡會留下一個等待中的 `import` job，不影響任何事。
- `main` 有更新？執行 `git -C /srv/cst pull`；如果 `system/docker/` 有變動，要重新建置（步驟 3）。
- HTTPS 與其他設定：[Testing runner](https://github.com/willyistaken/Contest-Setting-Tool/wiki/GitHub-and-testing-runner#testing-runner)、
  [nginx and TLS](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS)。

## 4. 在評測機上舉行比賽（主辦方）

評測機直接從比賽分支 `git clone` 後執行，執行期間不需要連上 GitHub。

**主機需求**：x86-64 Linux，具備 cgroup v2、rootful Docker Engine、Compose v2、Bash
和 Git。

詳情：[Contest operations](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Contest-operations)、
[nginx and TLS](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS)、
[Offline deployment](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Offline-deployment)

1. Clone 比賽分支並建置 Docker image：

   ```sh
   git clone -b contest/final <your-repo-url> contest
   cd contest
   docker build --target build -t cst-build:local system/docker
   docker build -t cst-cms:local system/docker
   ```

2. 設定 `system/.env`。填入 `PRODUCTION_PASSWORD` 和
   `PRODUCTION_ADMIN_PASSWORD`（例如用 `openssl rand -hex 32` 產生）：

   ```sh
   cp -n system/.env.example system/.env
   chmod 600 system/.env
   "${EDITOR:-nano}" system/.env
   ```

   只有打算啟用 HTTPS 時才需要：在第一次 `docker compose up` 之前建立 `system/certs/`
   （`mkdir -p system/certs`），否則 Docker 會以 root 擁有者建立它，接著照
   [nginx and TLS](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS)
   設定。

3. 啟動 CMS、驗證比賽內容並匯入：

   ```sh
   docker compose -f system/compose.yaml --profile production up -d --no-build --wait
   system/scripts/check_contest.sh
   system/scripts/import_contest.sh
   ```

4. 開啟 CMS：
   - 選手介面：<http://localhost:8081/>
   - 管理介面：<http://localhost:8081/admin/>（使用者 `admin`）

   CMS 預設只監聽 `127.0.0.1`。開放給其他機器之前，請先閱讀
   [對外開放](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS#exposure)的說明。

5. 之後要套用 `contest/final` 的變更，pull 後更新：

   ```sh
   git pull --ff-only
   system/scripts/update_contest.sh                 # everything
   system/scripts/update_contest.sh --task graph    # one task
   ```

**離線評測機**：用 `docker save` 和 `docker load` 傳送 Docker image，用 `git bundle`
傳送儲存庫。請見
[Offline deployment](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Offline-deployment)。

## 5. 更新 template 工具（主辦方）

要從這個 template 引進較新的腳本、Docker 檔案或 workflow，又不動到你的題目和
`contest.yaml`，可以在新分支上暫存（stage）兩個完整 40 字元上游 commit SHA 之間的變更：

```sh
system/scripts/update_template.sh https://github.com/willyistaken/Contest-Setting-Tool <OLD_SHA> <NEW_SHA>
```

詳情：[Updating the template](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Updating-the-template)
