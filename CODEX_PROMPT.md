# Codexへ渡すプロンプト

## 初回プロンプト

このリポジトリのルートで作業してください。

最初に `AGENTS.md`、`openai.md`、`openai.plan.md`、
`docs/ARCHITECTURE.md`、`docs/OPERATIONS.md` を順に読み、
設計を変更せずに `openai.plan.md` の Phase 0 だけを実行してください。

M4 Max Apple Silicon環境です。Python環境は
ACE-Step upstream、Workbench、pymssの3つに分離してください。
pymssモデルは必ず元版の
`MelBandRoformer4StemFTLarge.ckpt` を使い、`ver2.ckpt` へ変更しないでください。

作業後は、実行コマンド、確認結果、失敗、次Phaseへ進めるかを報告し、
勝手にPhase 1へ進まないでください。

## Phase継続プロンプト

`openai.plan.md` の次の未完了Phaseだけを実行してください。
`AGENTS.md` の不変条件を守り、変更前に対象ファイルを確認し、
変更後にそのPhaseの検証コマンドを実行してください。

完了報告には以下を含めてください。

- 実行したPhase
- 変更ファイル
- 実行コマンド
- 成功した確認
- 未実行または失敗した確認
- ログ位置
- 次Phaseへ進めるか

## セットアップを一気に進めるプロンプト

`AGENTS.md` と `openai.plan.md` を読み、
Phase 0からPhase 4までを順番に実行してください。
各Phaseの検証に失敗したらそこで停止し、後続Phaseへ進まないでください。
既存のモデルやPython環境を見つけても無断で削除せず、再利用可否を確認してください。

## 不具合修正プロンプト

以下の実測エラーだけを最小修正してください。

1. まずログと再現手順を確認
2. 原因を `workbench/services/`、`scripts/`、upstreamの順に切り分け
3. upstreamは原則編集しない
4. 回帰テストを追加
5. 関係ないリファクタリングをしない
6. 修正後に失敗していたコマンドを再実行

エラー:
（ここへ貼る）

## 軽量モデルが迷った場合の復帰プロンプト

作業を止めて、次だけを行ってください。

1. `AGENTS.md` の絶対条件を再読
2. `openai.plan.md` で現在のPhaseを特定
3. `git diff --stat` と `git status --short` を表示
4. 現在の失敗コマンドを1回だけ再現
5. 原因候補を最大3つに絞る
6. 最小の次操作を1つ提案

ファイルの全面書き換えや依存追加は行わないでください。
