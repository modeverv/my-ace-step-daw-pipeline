# AGENTS.md

このファイルはCodex向けの最優先作業規約です。

## 目的

M4 Max上に、次の一方向パイプラインを確実に構築する。

```text
Browser
  -> local FastAPI workbench
  -> ACE-Step 1.5 REST API
  -> generated candidates
  -> fixed pymss command
  -> MelBandRoformer4StemFTLarge
  -> 4 stems
  -> output/
  -> DAW / ACE Studio
```

## 最初に読む順序

1. `AGENTS.md`
2. `openai.md`
3. `openai.plan.md`
4. `docs/ARCHITECTURE.md`
5. `docs/OPERATIONS.md`
6. 対象コード

## 絶対条件

1. macOS Apple Siliconを対象にする。
2. Pythonは3.12を使う。
3. ACE-Step、Workbench、pymssのPython環境を分離する。
4. ACE-Step upstreamは `vendor/ACE-Step-1.5` に置き、原則編集しない。
5. ACE-Stepはtagと`ACESTEP_EXPECTED_COMMIT`を照合し、upstreamの`uv.lock`をfrozenで使う。
6. ACE-Stepは既定でMLX向け設定を使う。
7. pymssは `2.1.3` を標準pinし、`--device mlx` を使う。
8. 指定モデルは元版の `MelBandRoformer4StemFTLarge.ckpt` とする。
   `ver2.ckpt` へ勝手に変更しない。
9. Webサーバーは `127.0.0.1` にだけbindする。
10. GPU処理はWorkbench側で1ジョブずつ直列化する。
11. 任意コマンドを受け取って `shell=True` で実行するAPIを作らない。
12. OSコマンドは引数配列で固定し、入力パスを検証する。
13. Node.js、React、Docker、Redis、Celeryを追加しない。
14. 生成物やモデルをGit管理しない。
15. DAW書き出しでラウドネス正規化、リミット、EQを行わない。
16. 既存設計を別フレームワークへ置き換えない。
17. 成功していない処理を成功扱いにしない。
18. エラーを握りつぶさず、ジョブとログへ残す。
19. upstream APIの不明点は推測で固定せず、実際の `/docs` と
    `/v1/models` を確認する。
20. 変更は小さく行い、各段階でテストする。
21. ユーザーの既存pymss環境を破壊しない。

## 変更可能範囲

通常変更してよい:

```text
workbench/
scripts/
tools/
tests/
docs/
config/
Makefile
pyproject.toml
.env.example
```

原則変更禁止:

```text
vendor/ACE-Step-1.5/
models/
data/
output/
```

upstreamに修正が必要だと判断した場合は、先に理由、再現手順、
最小パッチ案を `openai.plan.md` の作業記録へ書く。
互換層で吸収できないと証明するまでupstreamを編集しない。

## 作業単位

一度に行うのは `openai.plan.md` の1 Phaseだけ。
Phase内でも次の単位で進める。

1. 現状確認
2. 変更
3. 静的確認
4. テスト
5. 実機確認
6. 結果記録

「ついでの全面リファクタリング」をしない。

## 依存関係

- Workbench依存は `pyproject.toml` にだけ追加する。
- pymss依存は `.venv-pymss` にだけ入れる。
- ACE-Step依存はupstreamの `uv.lock` を尊重する。
- グローバルPythonへ `pip install` しない。
- Homebrewで必要なのは基本的に `git`, `ffmpeg`, `libsndfile`, `uv`。
- 新しい依存を追加する前に標準ライブラリで代替できないか確認する。

## API互換層

ACE-Step APIアクセスは `workbench/services/acestep.py` に集約する。
pymss CLIアクセスは `workbench/services/pymss.py` に集約する。
ffmpeg書き出しは `workbench/services/exporter.py` に集約する。

UIやrouteから直接subprocessを起動しない。

## パス安全性

- 受け取った相対パスは必ず `Path.resolve()` する。
- `data/` または `output/` の配下であることを検証する。
- `..` で外へ出るパスを拒否する。
- upload filenameを保存パスへ直接使わない。
- symlink経由の脱出も拒否する。
- `open -R` は検証済みパスだけを対象にする。

## ジョブ規約

ジョブ状態:

```text
queued -> running -> succeeded
                  -> failed
```

- 生成と分離は同時実行しない。
- アプリ再起動時に `running` のまま残ったジョブはfailedへ移す。
- stdout/stderrは `data/logs/jobs/<job-id>.log` へ保存する。
- UIへ短いエラー、ログへ詳細を出す。
- generation / separation / exportにtimeoutを必ず設定する。

## 出力不変条件

4ステム名は固定:

```text
drums
bass
other
vocals
```

DAW書き出し名は固定:

```text
00_mix.wav
00_mix_original.wav
01_drums.wav
02_bass.wav
03_other.wav
04_vocals.wav
```

- 44.1kHz、2ch WAVで揃える。
- すべてゼロ位置から開始する。
- 元の生成ファイルを `00_mix_original.wav` として保持する。
- `manifest.json` にモデル、seed、prompt、lyrics、生成時刻、
  元ファイル、各SHA-256を残す。
- exportは一時ディレクトリで作り、最後にatomicに入れ替える。

## UIの最低要件

- プロジェクト作成・選択
- 参照音源アップロード
- prompt / lyrics
- profile
- duration / BPM / key / time signature / seed / batch
- 生成
- 候補試聴
- star / keep / reject
- メモ保存
- 前回条件の再利用
- 4ステム分離
- ステム試聴
- DAW書き出し
- Finder表示
- ACE Studio起動
- ジョブ状態と失敗理由

## 受け入れ条件

最低限、次をすべて満たして完了とする。

```bash
bash -n scripts/*.sh
.venv-app/bin/python -m compileall -q workbench tools scripts
.venv-app/bin/python -m pytest -q
node --check workbench/static/app.js
make doctor
make start
curl -fsS http://127.0.0.1:8001/health
curl -fsS http://127.0.0.1:8787/api/health
make smoke-generate
```

さらにブラウザで:

1. 10秒の候補を1つ生成できる。
2. 参照音源付き生成を1つ実行できる。
3. 生成音を再生できる。
4. 4ステム分離できる。
5. 4本を再生できる。
6. export先の6 WAVをDAWへ同時配置できる。
7. stem合計が元音源と概ね整合する。
8. 再起動後もプロジェクトと候補が残る。

## 完了報告

Codexの完了報告には必ず次を含める。

- 実行したPhase
- 変更ファイル
- 実行したコマンド
- 成功したテスト
- 未実行または失敗した確認
- モデル保存先
- 起動URL
- ログ保存先
- 次に利用者が行う操作

推測した成功報告は禁止。
