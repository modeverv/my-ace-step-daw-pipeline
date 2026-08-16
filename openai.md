# Project Specification: ACE Music Workbench

## 1. 背景

利用者はM4 Max 128GBのmacOS環境を持ち、ACE Studioも所有している。
AI中心の楽曲制作でクラウドクレジット消費を抑えるため、試行錯誤と
ステム分離をローカルへ寄せる。

既存のpymss利用経験では
`MelBandRoformer4StemFTLarge.ckpt` の4ステム分離結果が良かったため、
このモデルを標準採用する。

## 2. 目標

Webブラウザを制作コンソールとして使い、次を一貫して行う。

- ACE-Step 1.5のprompt/lyrics/reference生成
- draftとqualityの反復
- seedと条件の保存
- 候補の選別
- 固定モデルによる4ステム分離
- DAW用の再現可能な書き出し
- ACE Studioへの手動受け渡し

## 3. 非目標

初期版では実装しない。

- DAWのプロジェクトファイル自動生成
- ACE Studio内部操作の自動化
- VST/AUプラグイン
- 複数ユーザー
- LAN公開
- クラウド同期
- 任意シェル実行
- 楽曲の自動公開
- 自動マスタリング
- 波形編集
- 学習・LoRA作成
- ACE-Step built-in stem separationへの置換

## 4. 技術選定

### 4.1 ACE-Step

- Repository: `ace-step/ACE-Step-1.5`
- Pin: `.env` の `ACESTEP_REF` と `ACESTEP_EXPECTED_COMMIT`
- Default pin: `v0.1.8` / `dce621408bee8c31b4fcf4811682eb9359e1bc94`
- Dependency resolution: upstream `uv.lock`を`--frozen`で使用
- API: `http://127.0.0.1:8001`
- Backend: macOS Apple Silicon向けMLX設定
- Primary DiT: `acestep-v15-xl-turbo`
- Secondary DiT: `acestep-v15-xl-sft`
- LM: `acestep-5Hz-lm-4B`
- API workers: 1
- queue workers: 1
- offload: false

M4 Max 128GBでは容量節約より品質と反復速度を優先する。
ただし生成とpymss分離をWorkbenchで直列化する。

### 4.2 Stem separation

- Package: `pymss==2.1.3`
- Model alias: `melband_4stem_ft_large`
- Model type: `mel_band_roformer`
- Weight: `MelBandRoformer4StemFTLarge.ckpt`
- Config: 同じHugging Face repositoryの `config.yaml`
- Backend: `mlx`
- Output: WAV
- Expected stems: drums, bass, other, vocals

### 4.3 Workbench

- Python 3.12
- FastAPI
- SQLite WAL
- Jinja2
- Vanilla JS
- Single in-process queue worker
- Localhost only

ジョブ永続化はSQLite、実行キューはメモリとする。
再起動で失われたrunning jobはfailedへ変更する。
分散キューは不要。

## 5. 生成プロファイル

### draft

- model: `acestep-v15-xl-turbo`
- inference_steps: 8
- thinking: true
- use_cot_caption: true
- use_cot_language: true

目的: seed、構成、方向性の探索。

### quality

- model: `acestep-v15-xl-sft`
- inference_steps: 50
- thinking: true
- use_cot_caption: true
- use_cot_language: true

目的: 採用候補の品質優先再生成。

## 6. データモデル

### Project

- id
- name
- slug
- reference_path
- created_at

### Candidate

- id
- project_id
- status: unreviewed / starred / kept / rejected
- note
- profile
- model
- prompt
- lyrics
- request_json
- metadata_json
- audio_path
- stems_dir
- export_path
- created_at

### Job

- id
- kind: generate / separate / export
- project_id
- candidate_id
- status
- progress
- message
- payload_json
- log_path
- created_at
- updated_at

## 7. ファイル配置

作業ファイル:

```text
data/projects/<project-id>/
├── reference/
└── generations/<job-id>/
    └── <candidate-id>/
        ├── mix.wav
        └── stems/
            ├── raw/
            └── normalized/
                ├── drums.wav
                ├── bass.wav
                ├── other.wav
                └── vocals.wav
```

成果物:

```text
output/<project-slug>__<project-short-id>/<candidate-id>/
```

## 8. ACE-Step API契約

Workbenchは次を使う。

- `GET /health`
- `GET /v1/models`
- `POST /release_task`
- `POST /query_result`
- resultに含まれる `/v1/audio?path=...`

参照音源がある場合はmultipartの `reference_audio` を使う。
それ以外はJSONで送る。

resultはJSON文字列の場合があるため、二段階parseする。

## 9. コマンド契約

pymss:

```bash
.venv-pymss/bin/pymss infer melband_4stem_ft_large \
  -i /absolute/path/mix.wav \
  -o /absolute/path/stems/raw \
  --save-as-folder \
  --device mlx \
  --format wav
```

禁止:

```python
subprocess.run(user_text, shell=True)
```

許可:

```python
subprocess.run([
    pymss_bin, "infer", model_alias,
    "-i", validated_input,
    "-o", validated_output,
    "--save-as-folder",
    "--device", "mlx",
    "--format", "wav",
])
```

## 10. 失敗戦略

- ACE API offline: 生成ジョブをfailedにする。
- generation timeout: failed、task idをログに残す。
- result parse failure: 生レスポンスをログに残す。
- pymss nonzero: failed、stdout/stderrをログに残す。
- stem不足: export禁止。
- ffmpeg failure/timeout: exportをatomic反映しない。
- invalid path: HTTP 400/403。
- upload too large: HTTP 413。

## 11. 成功条件

ユーザーがブラウザだけで、参照選択から候補生成、選別、4ステム分離、
DAW書き出しまで進められること。ACE Studioは書き出しフォルダから
手動importする。
