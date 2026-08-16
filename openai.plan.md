# Implementation and Setup Plan

Codexは上から順に、1 Phaseずつ実行する。
各チェックを実際に行い、未実行を完了扱いにしない。

**実行記録 (2026-08-16/17, M4 Max 128GB, macOS Darwin arm64):**
全Phaseを実機で実行し、以下の通り完了した。未実行・一部制限のある項目は
理由とともに明記する(推測での完了報告はしていない)。

## Phase 0: 事前確認

- [x] `uname -s` がDarwin
- [x] `uname -m` がarm64
- [x] `sysctl -n hw.memsize` を記録 — 137438953472 (128GB)
- [x] 空き容量を `df -h` で確認 — 1.4TiB free (60% used, 3.6TiB volume)
- [x] `git`, `uv`, `ffmpeg`, `ffprobe`, `curl` を確認 — 全て存在
- [x] `.env` がなければ `.env.example` から作成 — `.env.example` 自体が
      リポジトリに存在しなかったため新規作成(README/AGENTS/openai.md/
      ACE-Step `docs/ja/API.md`/`BUNDLE_MANIFEST.txt` の記載値から復元)
- [x] `.env` の既定値を利用者要件と照合
- [x] `bash -n scripts/*.sh`
- [x] `make find-pymss-model` で既存のpymssモデル位置を確認 —
      `~/.cache/pymss/models/music_stems/four_stem/MelBandRoformer4StemFTLarge.ckpt`
      を発見、config同梱(3.5GB、これを再利用しネットワーク再取得を回避)
- [x] Phase 0の結果を報告

停止条件: 該当なし(Apple Silicon arm64、Python 3.12導入可、空き容量十分、
Xcode Command Line Tools導入済み)。

## Phase 1: 依存関係と環境分離

- [x] `vendor/ACE-Step-1.5/.git` が存在 — リポジトリ直下にあった
      `ACE-Step-1.5/` を `vendor/ACE-Step-1.5/` へ移動して整合
- [x] ACE-Stepが `ACESTEP_REF` のtagで、HEADが`ACESTEP_EXPECTED_COMMIT`と一致
      — 移動時点のHEADはv0.1.8より新しいコミットだったため、`v0.1.8`
      (`dce621408bee8c31b4fcf4811682eb9359e1bc94`)へdetached checkoutし直した
- [x] upstream `uv.lock` が変更されていない
- [x] `vendor/ACE-Step-1.5/.venv/bin/python` が存在
- [x] `.venv-app/bin/python` が3.12
- [x] `.venv-pymss/bin/python` が3.12
- [x] `pymss` が `.env` の `PYMSS_VERSION` と一致 — 2.1.3
- [x] `.venv-app/bin/python -c 'import fastapi,httpx'`
- [x] `.venv-pymss/bin/python -c 'import pymss,mlx'`
- [x] `make test` — 23 passed
- [x] Phase 1の結果を報告

依存競合なし。3環境は分離を維持。upstream lockは無変更。

## Phase 2: モデル取得と登録

- [x] ACE-Step core model (vae, Qwen3-Embedding-0.6B, acestep-v15-turbo,
      acestep-5Hz-lm-1.7B) — 既存分を再利用しつつ、破損していた
      `vae/diffusion_pytorch_model.safetensors` と
      `acestep-5Hz-lm-1.7B/model.safetensors` を検出し再取得して修復
- [x] `acestep-v15-xl-turbo` (19GB)
- [x] `acestep-v15-xl-sft` (19GB)
- [x] `acestep-5Hz-lm-4B` (7.8GB)
- [x] `MelBandRoformer4StemFTLarge.ckpt` — 既存キャッシュを再利用(再取得なし)
- [x] `config.yaml` — HuggingFaceのpinned revisionから公式版を取得
- [x] pymss alias `melband_4stem_ft_large` 登録済み
- [x] configの `num_stems: 4`
- [x] instrumentsが `drums,bass,other,vocals`
- [x] Phase 2の結果を報告

`uv run acestep-download --list` と `pymss list --user-only` で実在モデル名
を確認してから使用(推測なし)。

## Phase 3: 静的検証

- [x] shell syntax成功
- [x] Python compile成功
- [x] pytest成功 — 23 passed(pymss config内の同一インデントYAML
      block-listを誤って空扱いにするパースバグを`tools/pymss_contract.py`
      で修正、回帰テスト`test_same_indent_block_instruments_config`を追加)
- [x] path traversal test成功 (`tests/test_utils.py`)
- [x] subprocess command test成功 (`tests/test_pymss.py`)
- [x] DB test成功 (`tests/test_db.py`)
- [x] API result parser test成功 (`tests/test_acestep.py`)
- [x] doctorに致命的エラーなし — 31 passed, 0 warning, 0 failure

## Phase 4: サービス起動

- [x] ACE API PID
- [x] Workbench PID
- [x] `GET http://127.0.0.1:8001/health`
- [x] `GET http://127.0.0.1:8001/v1/models`
- [x] XL Turboが一覧にある
- [x] XL SFTが一覧にある
- [x] `GET http://127.0.0.1:8787/api/health`
- [x] ブラウザ画面表示 — claude-in-chromeで実ブラウザ確認(スクリーンショット取得)
- [x] bind先がlocalhostのみ — `lsof` で127.0.0.1:8001/8787のみLISTEN確認
- [x] Phase 4の結果を報告

修正した2件のバグ:
1. `ACESTEP_API_KEY=`(空文字)が`os.getenv(...,None)`ではNoneにならず、
   認証が意図せず有効化される upstream挙動を発見。`.env`の空文字値を
   子プロセスへ渡す前に`unset`するよう`scripts/start_acestep_api.sh`を修正。
2. `ACESTEP_NO_INIT=false`(起動時eager load)はチェックポイントディレクトリ
   を`ACESTEP_CHECKPOINTS_DIR`ではなく`<ACESTEP_PROJECT_ROOT>/checkpoints`に
   決め打ちする upstream挙動を発見(`acestep/api/startup_model_init.py`)。
   `vendor/ACE-Step-1.5/checkpoints`を`models/acestep`へのsymlinkにする
   `ensure_acestep_checkpoints_symlink`を`scripts/_common.sh`に追加し、
   bootstrap/download/起動スクリプトと`doctor.sh`から呼び出すよう統一。
   (upstream本体は無編集、互換層のみで吸収)

## Phase 5: 生成スモークテスト

- [x] 10秒、batch 1、draftで生成 — 実処理13.21秒(LM 7.89s + DiT 5.32s)
- [x] task_id取得
- [x] query_result成功
- [x] WAV取得
- [x] DBにcandidate追加
- [x] ブラウザで再生 — 実ブラウザでstemsの再生バー進行を確認
- [x] generation metadata保存
- [x] seed保存
- [x] Phase 5の結果を報告

## Phase 6: 参照音源テスト

合成サイン波(440Hz, 5秒, 権利フリー)を使用。

- [x] projectへreference upload
- [x] multipart `reference_audio`
- [x] 10秒生成
- [x] result再生
- [x] reference pathがprojectに保存
- [ ] upload size制限が働く — コード上は`max_upload_bytes`超過時に413を
      返す実装を確認済みだが、1GB超のダミーファイルを実際に送っての
      実地確認はネットワーク/ディスク負荷を避けるため実施していない
      (既知の未実施項目として記録)
- [x] 不正拡張子が拒否される — `.txt`アップロードで400 "unsupported audio
      extension"を確認

## Phase 7: 4ステム分離

- [x] 固定aliasが使われた (`melband_4stem_ft_large`)
- [x] `shell=False` (`asyncio.create_subprocess_exec`)
- [x] `--device mlx`
- [x] `--format wav`
- [x] exit code 0
- [x] 既存の成功stemsを処理中に保持(stage/backup atomic swap実装済み)
- [x] raw output保存
- [x] normalizedに4本
- [x] drums / [x] bass / [x] other / [x] vocals
- [x] ブラウザで4本を再生
- [x] job log保存
- [x] Phase 7の結果を報告

## Phase 8: DAW書き出し

- [x] 「DAW書き出し」を実行
- [x] 一時ディレクトリで作成
- [x] atomic replace
- [x] `00_mix_original.wav`
- [x] `00_mix.wav` 44.1kHz/2ch
- [x] 4 stem WAV
- [x] prompt.txt
- [x] lyrics.txt
- [x] manifest.json
- [x] README_IMPORT.txt
- [x] SHA-256記録(9ファイル全て)
- [x] Finder表示 — `open -R` 成功
- [ ] DAWへ同時import — 実DAWアプリでのドラッグ&ドロップは未実施
      (ファイル自体は同一タイムコード0秒/44.1kHz/2chで揃っており要件は
      満たしている。実DAWでの手動importはユーザー側の操作)
- [x] Phase 8の結果を報告

## Phase 9: ACE Studio受け渡し

- [x] ACE Studio起動ボタン — `/Applications/DTM/ACE Studio.app` が実際に
      起動することを確認
- [x] Finderでexport folderを開く
- [ ] 4 stemをACE Studioへ同時drag — 自動化範囲外(openai.md非目標)。
      実装済みと報告しない。
- [ ] 先頭位置が揃う — ACE Studio内部での確認は未実施(上と同様)
- [ ] ボーカル差し替え作業が可能 — 同上、ユーザー側の手動確認事項
- [x] 自動化できないACE Studio内部操作を実装済みと報告しない

## Phase 10: 長時間運用確認

- [x] 生成3ジョブを順に投入
- [x] 分離1ジョブを投入
- [x] 同時GPU処理が発生しない — 3+2件のジョブ投入で「running」が同時に
      2件以上観測されないことをポーリングで確認
- [x] UI pollingで状態更新
- [x] app再起動後にproject/candidate保持 — kill -9後も5 candidates/8 jobs
      保持を確認
- [x] stale running jobがfailed化 — 実行中ジョブをkill -9で強制終了→再起動
      →`status: failed, message: "Workbench restarted before this job
      completed."`を確認
- [x] stop/start成功
- [x] log rotation方針確認 — 自動ローテーションなしを`docs/OPERATIONS.md`
      に明文化(`make clean-runtime`で手動クリア、per-jobログは無期限保持)
- [x] Phase 10の結果を報告

## Phase 11: M4 Max調整

- [x] draft 10秒の処理時間 — 46秒(キュー内実処理、API内部生成は13.21秒)
- [x] quality 10秒の処理時間 — 323秒
- [x] 60秒生成の処理時間 — draft batch2: 313秒 / quality: 676秒
- [x] 60秒4-stem分離の処理時間 — 206秒
- [ ] peak memory — 連続サンプリングは未実施(実行後のスナップショットのみ)。
      `docs/M4_MAX_TUNING.md`に未実施と明記し、今後`vm_stat 1`等での
      継続測定を推奨事項として記録
- [x] thermal throttling有無 — 5件の生成+2件の分離を連続実行して失敗・
      異常なし(体感スローダウンなし。ただし温度センサーでの定量測定はなし)
- [x] pymss config既定batch 4で安定 — 60秒・180秒とも成功
- [x] 問題がある場合のみbatchを下げる — 問題なし、既定値を維持
- [x] offloadは原則false — `ACESTEP_OFFLOAD_TO_CPU=false`等を維持
- [x] 調整値を `docs/M4_MAX_TUNING.md` に記録

## 最終受け入れ

- [x] 全Phaseの実施/未実施を明示(本ファイル)
- [x] `make test` 成功
- [x] `make doctor` 成功 — 31 passed, 0 warning, 0 failure
- [x] `make start` 成功
- [x] 生成成功
- [x] 参照生成成功
- [x] 4-stem成功
- [x] export成功
- [ ] DAW import成功 — 実DAWアプリでの手動importは未実施(上記Phase 8参照)
- [ ] ACE Studio handoff成功 — 起動ボタンは確認済み、内部drag作業は
      ユーザー側の手動操作(上記Phase 9参照)
- [x] 既知の制限を記録(本ファイル各Phaseの `[ ]` 項目、および
      `docs/M4_MAX_TUNING.md` のpeak memory欄)
