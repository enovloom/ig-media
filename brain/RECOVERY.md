最優先：SCENEPALETTE.md。現在は1日2本（18/22時）、未来6本（3日分）。Storiesは別に1日1枚。

# 2026-12-12からの復旧運用

本人の最新指示を優先し、シーンパレットの無料モニター獲得を主目的にする。note/KAILOOPを投稿では案内しない。投稿は日本時間18・22時の2本。本人の出演や素材提供を待たず、既存の素材・生成・投稿システムを使う。

## 毎朝の分析・補充

1. 両repoのmainを取得し、notesが非公開か確認。既存のAGENTS、PLAYBOOK、CODEX、brand、formatと直近の学び・実験を読む。
2. `queue_check.py`、`publication_check.py`、`inventory_check.py`を実行。inventoryは両queueの未来6枠を照合する。終了コード1は在庫不足・未生成・失敗・重複のいずれかなのでJSONを読む。auto/mediaとmediaも取得してから完成在庫を判定する。
3. 最新insightsを復号して24/72時間以上の成績を確認。30時間以上古い場合だけ既存insightsを1回dispatchし、完了後に取得。数値・鍵は公開repoへ保存しない。
4. 空いている枠だけ新作を補充する。未来6枠を毎日確認し、通常は2本を足す。既存予約を同じIDのまま維持し、本人の方針変更時は未公開・非処理中・2時間以上先の予約を改訂する。実験の観測待ちでも在庫補充を止めない。14日以内の同じ話題を避ける。公開済み・処理中・人の予約は編集しない。未承認・held・failed・missedがある枠は原因を調べ、別IDの重複作成で解消しない。
5. 生成余裕は2時間以上。間に合わない枠は遡って公開せず不足と記録する。`scenes.json`の検査、実MP4の全デコード、0秒・1.6秒・中盤・最後の目視を完了する。prepared_v1では本文・絵コンテ・MP4・SHA256を一致させる。
6. push直前にmainを再取得してqueue_checkを再実行。競合時は枠を照合し直す。既存renderを実行し、承認状態とrender.jsonを読み戻す。Pages反映後、実配信先のpost.json・MP4または全カルーセル画像を取得して一致を確認。inventoryのreadyCount=6を確認して補充完了とする。ローカル台本だけ・pushだけを予約完了としない。

### 素材が一部しか手元にない時の検査

全ファイルを取得できた場合は通常どおり検査する。大きなフォントだけが取得できない場合は、検査対象と同じコミットのGitツリーで `studio/fonts/NotoSansJP.ttf` のblob IDを確認し、フォントのない作業用コピーで `python3 brain/tools/inventory_check.py --repo . --font-blob <確認したblob ID>` を実行する。代替フォントは置かない。検証済みのIDと本番生成時のフォントのSHA256が対応し、台本・生成プログラム・その他の入力素材・全配信素材が一致する場合に限り完成と数える。未知のID、入力素材や出力の不一致は未検証として扱う。予約IDがある枠を空き扱いで追加しない。

### 計測から次の原稿に反映する時

`followers_count` はフォロワー、`follows_count` はフォロー中。集計の時刻をそろえ、アカウント全体の増減を一つの投稿の成果に帰属させない。リールの平均視聴時間が動画尺を大幅に超える時は元データと単位を確認し、再生数が少ない段階で冒頭の良否を決めない。取得できない指標は未確認として残す。

## 各投稿枠の公開確認と復旧

既存GitHub cronに加え、既存Codex定期処理が18/22時JSTにも実行する。朝8時は上記の分析と補充を行い、他の枠は配信確認を主にする。投稿時刻ぴったりの公開を保証する仕組みではない。

- 最新mainの状態とActions実行中を先に確認。期限に達した承認済み予約があり、autopost実行中でなければ既存 `autopost.yml` をmainへ1回dispatchする。新しいInstagram投稿APIを作らない。
- 終了を待ち、mainを取得してstateのpublished・media ID・permalink・postedAtを照合する。必要なら既存insightsを更新しInstagram側のtimestampと本文を照合。予約時刻と実公開時刻を分ける。
- 失敗した場合、ジョブとログから原因を特定。素材不達ならPages/MP4、生成エラーなら台本・checksum、競合ならmain再取得を直し、状態を照合して既存ワークフローを再実行する。接続やトークンの失効は本人対応事項として明記。
- published/publishingを再送しない。特に `2026-10-30-2000_carousel_newstaff` は公開不明の旧publishingなので、状態を消したり再送したりしない。failed/missedも状態を消して強制再送しない。
- 遅延した未公開のCodex予約を移動する必要があるときはIDを維持し、今日の実公開数と予約数が2本を超えないようqueue_checkで確認する。過去の欠落をまとめて連投しない。
- 実際の結果を非公開notesの日報へ保存。次の枠でも確認を続け、日報や設定変更だけで完了扱いにしない。

## 制作の検証
SCENEPALETTE.mdの条件で、18時はカルーセル、22時は声かけ→場面→アプリの順。実画像・動画、表紙9枚一覧、冒頭2案、キャプション、ハッシュを検証。カルーセルもrender.jsonと画像ごとのSHA256を検証する。Storiesはフィード在庫とは別カウント。

旧E017は過去の分析資料。シーンパレット切替後は別群とし、成果・DMを混同しない。

## シーンパレットの制作コマンド
`scenepalette_v1`は `node studio/check.mjs <scenes.json>` の後、`node studio/render-scenepalette.mjs <scenes.json> /tmp/<id>/video.mp4` でプレビュー。既存renderが本番生成・承認する。Storiesも同じrender/autopostで生成・公開し、`auto/stories/state.json`で結果を確認する。フィードとStoriesは状態・在庫を分ける。各画像のaltTextはcarouselのpost.jsonへ入れる。

分析は復号後のsnapshotに `python3 brain/tools/scenepalette_review.py --snapshot /tmp/rows.json --repo . --out <private-notes>/brain/scenepalette/<日付>-metrics.json` を実行。24/72時間ちょうどでない数字は取得時の経過時間を併記する。ボス報告のDM原票を上書きせず別に残す。

2026-12-12の実API確認では、リールのprofile_visits/followsは「このmedia product typeでは未対応」と返った。0に置換しない。insightsは各回でこの可否を確認し、同じ未対応エラーを全履歴へ繰り返さずnullとして保持する。カルーセルは別に取得を続ける。

## 2026-12-13 未起動時の扱い
定期処理は設定がactiveでも実行履歴・公開stateを別に確認する。停止状態になった時刻と分かる範囲の原因をnotesへ残す。停止理由が取得できない場合は不明と書き、再有効化だけで継続稼働を証明したことにしない。
publisherは前日以前の未公開予約を翌朝そのまま送らず、state/IDを維持して延期を通知する。当日実公開の上限（settings.postsPerDay、Storiesは1枚）に達した場合も送らない。plannerは未公開のCodex予約だけを同IDで次の空き枠へ移し、18/22時・1日2本を維持する。公開遅延で冒頭比較の実時間間隔や時間帯がずれた場合、同条件比較として判定しない。

## 同時起動と保存失敗への対応
- 公開は既存の autopost の main のみ。待機していた処理は開始時に最新 main へ早送りし、停止設定・保留・状態を読み直す。実行中のコードに差分がある時は送信しない。過去の実行を「Re-run」でやり直さない。
- 実公開の直前に対象1件の publishing を main に通常 push し、成功した場合だけ公開する。1件ごとに published を保存。処理中も開始した日本時間当日の上限に含める。停止中、アカウント違い、記録の競合、応答不明では再送しない。
- 成否の判定では、当日の全実行を調べる。失敗ジョブでも公開と保存が別ステップなら公開済みの場合がある。ログの公開リンクを両 state の記録・実アカウントと照合し、同じ予約の異なるリンク、公開後の保存失敗、処理中のままの状態は要確認。古い状態へ戻さない。記録の補完が必要でも Instagram へ再送しない。
- 検証時は python3 cloud/tests/test_publication_ledger.py と pwsh -NoProfile -File cloud/tests/publish.test.ps1 を使う。いずれも外部へ投稿しない。
