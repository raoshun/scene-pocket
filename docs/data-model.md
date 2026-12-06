# データベース設計

PostgreSQLを使用する。主要なテーブルは以下。

| テーブル | 主な情報 |
| --- | --- |
| projects | プロジェクト情報 |
| videos | 元動画の情報 |
| scenes | 検出されたシーン |
| scene_analyses | VLMによる解析結果 |
| audio_analyses | 音声解析結果 |
| edit_plans | 編集プラン |
| edit_segments | 編集対象区間 |
| render_outputs | 生成動画 |
| jobs | 非同期ジョブ |
| app_settings | アプリ設定 |

## 設計方針

- `edit_plans` と `edit_segments` は分離する。これによって同じ解析結果を利用して複数の編集プランを作成できる。
- 動画解析結果（`scenes` / `scene_analyses` / `audio_analyses`）と編集プロジェクト（`edit_plans` 以降）を分離し、解析の再実行なしに複数の編集結果を生成できるようにする（[処理パイプライン](pipeline.md#2-解析結果のキャッシュ)参照）。
- ジョブの進捗はRedisだけでなく `jobs` テーブルにも保存し、ブラウザを再アクセスしても正しい状態を表示できるようにする。
