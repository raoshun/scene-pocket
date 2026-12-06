# ストレージ設計

MinIOを利用する。

## バケット構成

```
scene-pocket/
  projects/
    {project_id}/
      source/
        original.mov

      thumbnails/
        main.jpg

      scenes/
        scene-001.jpg
        scene-002.jpg
        scene-003.jpg

      analysis/
        metadata.json
        scenes.json
        audio.json

      plans/
        plan-001.json
        plan-002.json

      outputs/
        output-001.mp4
        output-002.mp4
```

## 保存方針

| データ | 保存期間 |
| --- | --- |
| 元動画 | ユーザーが削除するまで |
| シーン画像 | 元動画と同じ |
| AI解析結果 | 元動画と同じ |
| 編集プラン | 元動画と同じ |
| 生成動画 | ユーザーが削除するまで |
| 一時ファイル | 処理完了後に削除 |

元動画と生成動画は分けて管理する。元動画は再編集のために残すが、ストレージ容量が増えるため、将来的には自動削除ポリシーを設定できるようにする。
