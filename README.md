# ACE Music Workbench for M4 Max

ACE-Step 1.5で曲案を大量に試し、採用候補だけを
`MelBandRoformer4StemFTLarge.ckpt` + pymssで4ステム分離し、
DAWまたはACE Studioへ渡すためのローカル制作ワークベンチです。

このリポジトリは、Codexの軽量モデルでも作業を迷いにくいように、
構成・手順・受け入れ条件を固定しています。モデル本体は同梱しません。

## 完成時のワークフロー

1. ブラウザでプロジェクトを作る。
2. 必要なら参照オーディオをアップロードする。
3. プロンプト、歌詞、BPM、キー、長さ、seedを入力する。
4. `draft`（XL Turbo）で複数案を作る。
5. 良いseedや条件を `quality`（XL SFT）で作り直す。
6. 候補をブラウザで試聴し、星・採用・却下・メモを付ける。
7. 採用候補だけ「4ステム分離」を押す。
8. `drums / bass / other / vocals` を試聴する。
9. 「DAW書き出し」を押し、`output/` の同一開始位置WAVを取り込む。
10. 必要な工程だけACE Studioへ持ち込む。

## 採用構成

- macOS Apple Silicon専用。想定機はM4 Max 128GB。
- ACE-Step 1.5は公式タグとcommitを二重固定し、upstreamの`uv.lock`を変更せずに独立環境で動かす。
- ACE-Step APIはApple Silicon向けMLX設定で起動する。
- M4 Max向け既定値:
  - 下書き: `acestep-v15-xl-turbo`、8 steps
  - 品質優先: `acestep-v15-xl-sft`、50 steps
  - LM: `acestep-5Hz-lm-4B`
  - offloadなし、API worker 1、生成キュー 1
- ステム分離:
  - `pymss==2.1.3`（custom model登録CLIとMLX挙動を固定）
  - 2.0.14へ下げない。Workbench固有aliasの`register/list --user-only/unregister`を使うため。
  - `MelBandRoformer4StemFTLarge.ckpt`
  - `mel_band_roformer`
  - MLX backend
- オーケストレーター:
  - FastAPI + SQLite +素のHTML/CSS/JavaScript
  - Node.js、Docker、Redisは使わない
- Webから実行できるOSコマンドは固定コマンドだけ。
  任意シェル入力欄は実装しない。

## まずCodexへ渡す

このZIPを展開し、リポジトリ直下でCodexを起動して、
`CODEX_PROMPT.md` の「初回プロンプト」をそのまま渡してください。

Codexには最初から全実装をやり直させず、次の順に確認させます。

```text
AGENTS.md
openai.md
openai.plan.md
CODEX_PROMPT.md
```

## 手動セットアップ

ZIP展開後に実行権限が失われていた場合だけ、最初に次を実行します。

```bash
chmod +x scripts/*.sh
```

通常のセットアップ:

```bash
cp .env.example .env

# 依存関係と3つの独立環境を構築。モデルはまだ取らない。
make bootstrap

# ACE-Step XLモデル、4B LM、pymssモデルを取得。
# 数十GBの空き容量と時間が必要。
make models

# 診断
make doctor

# ACE-Step APIとWorkbenchを起動
make start
# 同じ意味のエイリアス
make run
```

ブラウザ:

```text
http://127.0.0.1:8787
```

初回セットアップ(`make bootstrap` / `make models`)が済んでいれば、
2回目以降は `start_workbench.command` をFinderでダブルクリックする
(またはターミナルへ中身をコピペして実行する)だけで、
サービス起動とブラウザを開く操作をまとめて行えます。

停止:

```bash
make stop
```

テスト:

```bash
make validate
make smoke
```

実際に10秒生成まで行うスモークテスト:

```bash
make smoke-generate
```

## 既にpymssモデルを持っている場合

まずSpotlightと既定のモデルキャッシュから元版を探せます。

```bash
make find-pymss-model
# 別ボリュームも探す場合
./scripts/find_pymss_model.sh /Volumes/AudioModels ~/Downloads
```

元のチェックポイントと対応する `config.yaml` を指定します。

```bash
./scripts/setup_pymss_model.sh \
  /absolute/path/to/MelBandRoformer4StemFTLarge.ckpt \
  /absolute/path/to/config.yaml
```

チェックポイントだけある場合は、固定revisionの設定ファイルだけHugging Faceから取得できます。外部ファイルはコピーせず `models/pymss/` からsymlinkし、登録先を一本化します。

```bash
./scripts/setup_pymss_model.sh \
  /absolute/path/to/MelBandRoformer4StemFTLarge.ckpt
```

## ディレクトリ

```text
vendor/ACE-Step-1.5/       upstream本体。編集禁止
.venv-app/                 Workbench専用
.venv-pymss/               pymss専用
models/acestep/            ACE-Stepモデル
models/pymss/              4ステムモデル
data/                      DB、参照音源、生成途中、ログ
output/                    DAW/ACE Studio受け渡し
workbench/                 Webアプリ
scripts/                   セットアップ・起動・診断
docs/                      設計と運用
```

## 書き出し例

```text
output/my-song__12ab34cd/9f18.../
├── 00_mix.wav
├── 00_mix_original.wav
├── 01_drums.wav
├── 02_bass.wav
├── 03_other.wav
├── 04_vocals.wav
├── prompt.txt
├── lyrics.txt
├── manifest.json
└── README_IMPORT.txt
```

`00_mix.wav` とステムは44.1kHz・ステレオのWAVとして揃えます。
音量正規化は行いません。DAWでは全ファイルを同じ開始位置に置きます。

## 重要事項

- WebサーバーとACE-Step APIは既定で `127.0.0.1` にだけbindします。
- `output/` は再現可能な成果物置き場、`data/` は作業状態です。
- 参照オーディオは上書きせず固有名で保持し、queued jobの再現性を守ります。
- 参照オーディオ、生成物、モデル重みはGitへ入れません。
- upstreamのCLI/APIが変更された場合は、`workbench/services/` と
  `scripts/` の互換層だけを直し、全体を作り直さないでください。
- 参照音源の権利、生成物の類似性、公開先の規約は利用者側で確認します。

## 一次資料

- ACE-Step 1.5: https://github.com/ace-step/ACE-Step-1.5
- ACE-Step REST API: https://github.com/ace-step/ACE-Step-1.5/blob/main/docs/ja/API.md
- pymss: https://github.com/pymss-project/pymss
- 4-stem model: https://huggingface.co/SYH99999/MelBandRoformer4StemFTLarge
