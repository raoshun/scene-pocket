import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { listScenes, sceneThumbnailUrl, type Scene } from "../api/client";
import { formatDuration } from "../lib/format";
import { CARD, PAGE_PADDING, PRIMARY_BTN, SECONDARY_BTN } from "../lib/styles";

// ワーカーが生成したサムネイルを表示する。未生成・読み込み失敗時はプレースホルダのまま
function SceneThumb({
  projectId,
  scene,
  label,
}: {
  projectId: string;
  scene: Scene;
  label: string;
}) {
  const [failed, setFailed] = useState(false);

  return (
    <div className="flex aspect-video w-28 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-gray-200 text-gray-400">
      {scene.thumbnail_key && !failed ? (
        <img
          src={sceneThumbnailUrl(projectId, scene.id)}
          alt={label}
          className="h-full w-full object-cover"
          loading="lazy"
          onError={() => setFailed(true)}
        />
      ) : (
        <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
          <path d="M8 5v14l11-7z" />
        </svg>
      )}
    </div>
  );
}

export default function ScenesPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();
  const [scenes, setScenes] = useState<Scene[] | null>(null);
  const [excluded, setExcluded] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!projectId) return;
    listScenes(projectId)
      .then(setScenes)
      .catch((e: Error) => setError(e.message));
  }, [projectId]);

  const totalSeconds = useMemo(
    () =>
      (scenes ?? [])
        .filter((s) => !excluded.has(s.id))
        .reduce((sum, s) => sum + (s.end_seconds - s.start_seconds), 0),
    [scenes, excluded],
  );

  const toggle = (id: string) => {
    setExcluded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  return (
    <main className={`mx-auto min-h-dvh max-w-md ${PAGE_PADDING} pb-28`}>
      <header className="flex items-center justify-between py-4">
        <h1 className="text-lg font-bold">シーン確認</h1>
        <Link to="/" className="text-sm text-indigo-600">
          ホーム
        </Link>
      </header>

      <p className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
        使いたくないシーンだけチェックを外してください（初期値は全て採用）
      </p>

      {error && <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      {scenes === null ? (
        <p className="mt-6 text-gray-500">読み込み中…</p>
      ) : scenes.length === 0 ? (
        <div className="mt-6 text-center text-gray-500">
          <p>まだシーンがありません（解析が完了すると表示されます）。</p>
          <Link to="/" className={`${SECONDARY_BTN} mt-4 inline-block`}>
            ホームに戻る
          </Link>
        </div>
      ) : (
        <>
          <p className="mt-4 text-sm text-gray-600">
            全 {scenes.length} シーン · 採用 <span className="font-bold">{formatDuration(totalSeconds)}</span>
          </p>

          <ul className="mt-3 space-y-4">
            {scenes.map((scene, i) => {
              const adopted = !excluded.has(scene.id);
              return (
                <li
                  key={scene.id}
                  className={`${CARD} p-4 ${adopted ? "" : "opacity-50"}`}
                  aria-label={`シーン ${i + 1}`}
                >
                  <div className="flex gap-3">
                    <SceneThumb
                      projectId={projectId ?? ""}
                      scene={scene}
                      label={`シーン ${i + 1} のサムネイル`}
                    />
                    <div className="min-w-0 flex-1">
                      <p className="text-xs text-gray-500">
                        シーン {i + 1} · {formatDuration(scene.start_seconds)}〜
                        {formatDuration(scene.end_seconds)}（
                        {formatDuration(scene.end_seconds - scene.start_seconds)}）
                      </p>
                      <p className="mt-1 text-sm text-gray-800">
                        {scene.description || "解析結果がありません"}
                      </p>
                      {scene.event_value != null && (
                        <p className="mt-1 inline-block rounded-full bg-indigo-50 px-2 py-0.5 text-xs text-indigo-700">
                          重要度 {scene.event_value}/10
                        </p>
                      )}
                    </div>
                  </div>
                  <label className="mt-3 flex items-center gap-2 border-t border-gray-100 pt-3 text-sm">
                    <input
                      type="checkbox"
                      className="h-4 w-4"
                      checked={adopted}
                      onChange={() => toggle(scene.id)}
                    />
                    このシーンを使う
                  </label>
                </li>
              );
            })}
          </ul>
        </>
      )}

      <div className="fixed inset-x-0 bottom-0 border-t border-gray-200 bg-white/95 p-4 backdrop-blur">
        <div className="mx-auto max-w-md">
          <p className="mb-2 text-center text-sm text-gray-600">
            選択合計 <span className="font-bold">{formatDuration(totalSeconds)}</span>
          </p>
          <button
            type="button"
            className={`${PRIMARY_BTN} ${scenes?.length ? "" : "opacity-50"}`}
            disabled={!scenes?.length}
            onClick={() => projectId && navigate(`/projects/${projectId}/result`)}
          >
            動画を再生成
          </button>
        </div>
      </div>
    </main>
  );
}
