#!/usr/bin/env bash
# ACE Music Workbench - ワンクリック起動
#
# 使い方:
#   1. Finderでこのファイルをダブルクリックする
#      (または、ターミナルにこのファイルの内容ごとコピペして実行する)
#   2. ACE-Step APIとWorkbenchが起動し、準備ができたら自動でブラウザが開く
#      (http://127.0.0.1:8787)
#
# 初回セットアップ (依存関係インストール・モデルダウンロード) が
# まだの場合は、先にターミナルで次を実行してください:
#   cp .env.example .env
#   make bootstrap
#   make models
set -euo pipefail

# このファイル自身のディレクトリ (= リポジトリ直下) へ移動する。
# ダブルクリックでもコピペ実行でも、どこから呼ばれても正しい場所で動く。
#cd "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd ~/Sync/sync_dtm/ai

if [[ ! -x ".venv-app/bin/python" ]]; then
  echo "==============================================================="
  echo " 初回セットアップがまだのようです。"
  echo " ターミナルで次を順に実行してください:"
  echo ""
  echo "   cp .env.example .env"
  echo "   make bootstrap"
  echo "   make models"
  echo "   make run"
  echo "==============================================================="
  read -r -p "Enterキーで閉じます..." _
  exit 1
fi

echo "ACE Music Workbench を起動しています..."
make run

echo
echo "起動しました。ブラウザが開かない場合は http://127.0.0.1:8787 を開いてください。"
read -r -p "Enterキーでこのウィンドウを閉じます..." _
