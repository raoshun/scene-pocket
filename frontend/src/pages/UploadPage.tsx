import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { acquireScreenWakeLock, analyzeProject, type Video } from "../api/client";
import { VideoUpload, type UploadSnapshot } from "../api/videoUpload";
import { formatBytes, formatDuration } from "../lib/format";
import { CARD, PAGE_PADDING, PRIMARY_BTN } from "../lib/styles";

type Style = "auto" | "highlights" | "natural";

const STYLE_OPTIONS: { value: Style; label: string }[] = [
  { value: "auto", label: "おまかせ" },
  { value: "highlights", label: "見どころ重視" },
  { value: "natural", label: "自然な流れ重視" },
];

interface LocationState {
  file?: File;
  defaultName?: string;
}

const IDLE_SUBSCRIBE = () => {};
const IDLE_SNAPSHOT: UploadSnapshot = { status: "uploading", percent: 0, error: null };
const getIdleSnapshot = () => IDLE_SNAPSHOT;

// アップロードと読み合いにならないよう、長さと解像度はプレビューを開いたときだけ読む
function useVideoMeta(objectUrl: string | null) {
  const [meta, setMeta] = useState<{ duration: number; width: number; height: number } | null>(
    null,
  );

  useEffect(() => {
    if (!objectUrl) return;
    const video = document.createElement("video");
    video.preload = "metadata";
    const onLoaded = () => {
      setMeta({
        duration: video.duration,
        width: video.videoWidth,
        height: video.videoHeight,
      });
    };
    video.addEventListener("loadedmetadata", onLoaded);
    video.src = objectUrl;
    return () => {
      video.removeEventListener("loadedmetadata", onLoaded);
    };
  }, [objectUrl]);

  return meta;
}

export default function UploadPage() {
  const navigate = useNavigate();
  const state = (useLocation().state ?? {}) as LocationState;
  const file = state.file ?? null;
  const defaultName = state.defaultName ?? "";

  const [task, setTask] = useState<VideoUpload | null>(null);
  const subscribeUpload = useCallback(
    (listener: () => void) => (task ? task.subscribe(listener) : IDLE_SUBSCRIBE),
    [task],
  );
  const snapshot = useSyncExternalStore(
    subscribeUpload,
    task ? task.getSnapshot : getIdleSnapshot,
  );

  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const meta = useVideoMeta(previewUrl);

  const [name, setName] = useState(defaultName);
  const [targetSeconds, setTargetSeconds] = useState(30);
  const [customSeconds, setCustomSeconds] = useState("");
  const [style, setStyle] = useState<Style>("auto");
  const [keepAudio, setKeepAudio] = useState(true);

  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // この画面を開いた時点で転送を始め、設定を入力している時間と重ねる
  useEffect(() => {
    if (!file) {
      navigate("/", { replace: true });
      return;
    }
    const upload = VideoUpload.ensure(defaultName, file);
    upload.cancelScheduledAbandon();
    setTask(upload);
    // 解析を頼まないまま画面を離れたら、転送を中止して作りかけのプロジェクトを消す
    return () => upload.scheduleAbandon();
  }, [file, defaultName, navigate]);

  // 画面がロックされると送信は中止されるため、転送中はロックを抑止する
  useEffect(() => {
    if (snapshot.status !== "uploading") return;
    let release: (() => void) | null = null;
    let cancelled = false;
    void acquireScreenWakeLock().then((fn) => {
      if (cancelled) {
        fn();
        return;
      }
      release = fn;
    });
    return () => {
      cancelled = true;
      release?.();
    };
  }, [snapshot.status]);

  useEffect(() => {
    if (!previewUrl) return;
    return () => URL.revokeObjectURL(previewUrl);
  }, [previewUrl]);

  if (!file) return null;

  const resolvedTarget =
    targetSeconds === -1 ? Math.round(Number(customSeconds)) : targetSeconds;
  const canStart =
    !waiting && !!task && name.trim().length > 0 && resolvedTarget >= 5 && resolvedTarget <= 600;

  const showPreview = () => {
    if (!previewUrl) setPreviewUrl(URL.createObjectURL(file));
  };

  // 転送は画面を開いたときに 1 度だけ始まっている。ここでは完了を待って解析を頼むだけ
  const start = async () => {
    if (!canStart || !task) return;
    setWaiting(true);
    setError(null);
    let video: Video;
    try {
      video = await task.waitUntilUploaded();
    } catch (e) {
      setError(e instanceof Error ? e.message : "動画の送信を完了できませんでした");
      setWaiting(false);
      return;
    }
    try {
      task.markAnalysisStarted();
      const result = await analyzeProject(video.project_id);
      navigate(`/projects/${video.project_id}/jobs/${result.job_id}`, { replace: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : "解析の開始に失敗しました");
      setWaiting(false);
    }
  };

  const uploaded = snapshot.status === "done";

  return (
    <main className={`mx-auto min-h-dvh max-w-md ${PAGE_PADDING} pb-10`}>
      <header className="py-4">
        <Link to="/" className="text-sm text-indigo-600">
          ← ホーム
        </Link>
      </header>

      {previewUrl ? (
        <div className="overflow-hidden rounded-2xl bg-black">
          <video src={previewUrl} controls playsInline className="max-h-64 w-full" />
        </div>
      ) : (
        <div className="rounded-2xl bg-gray-100 px-4 py-6 text-center">
          <p className="text-sm text-gray-600">プレビューはまだ読み込んでいません</p>
          <button
            type="button"
            onClick={showPreview}
            className="mt-3 rounded-full bg-white px-4 py-2 text-sm font-medium text-indigo-700 ring-1 ring-gray-300 active:bg-gray-50"
          >
            プレビューを見る
          </button>
        </div>
      )}

      <section className={`${CARD} mt-4 p-4`}>
        <h2 className="text-sm font-semibold text-gray-700">動画の送信</h2>
        {snapshot.status === "failed" ? (
          <>
            <p className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
              {snapshot.error}
            </p>
            <button
              type="button"
              onClick={() => task?.retry()}
              className={`${PRIMARY_BTN} mt-3`}
            >
              最初から送り直す
            </button>
          </>
        ) : uploaded ? (
          <p className="mt-2 text-sm text-gray-600">
            {formatBytes(file.size)} の送信が終わりました。「編集を開始」で解析を始めます。
          </p>
        ) : (
          <>
            <div className="mt-2 flex items-center justify-between text-sm text-gray-700">
              <span>{snapshot.percent > 0 ? "動画を転送中…" : "転送を準備中…"}</span>
              <span className="tabular-nums text-gray-500">{snapshot.percent}%</span>
            </div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-gray-200">
              <div
                className="h-full rounded-full bg-indigo-600 transition-all"
                style={{ width: `${snapshot.percent}%` }}
              />
            </div>
            <p className="mt-2 text-xs text-gray-500">
              設定を入力している間にサーバーへ送ります。送信が終わるまでこの画面を開いたままにして
              ください（画面をロックしたりホームへ戻ると中止されます）。
            </p>
          </>
        )}
      </section>

      <section className={`${CARD} mt-4 p-4`}>
        <h2 className="text-sm font-semibold text-gray-700">動画情報</h2>
        <dl className="mt-2 space-y-1 text-sm text-gray-700">
          <div className="flex justify-between">
            <dt className="text-gray-500">ファイル名</dt>
            <dd className="max-w-[60%] truncate">{file.name}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500">長さ</dt>
            <dd>{previewUrl ? formatDuration(meta?.duration) : "プレビューを読むと表示"}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500">解像度</dt>
            <dd>{meta ? `${meta.width} × ${meta.height}` : "-"}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500">サイズ</dt>
            <dd>{formatBytes(file.size)}</dd>
          </div>
        </dl>
      </section>

      <section className={`${CARD} mt-4 p-4`}>
        <h2 className="text-sm font-semibold text-gray-700">編集設定</h2>

        <label className="mt-3 block text-sm text-gray-600" htmlFor="project-name">
          プロジェクト名
        </label>
        <input
          id="project-name"
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 text-base focus:border-indigo-500 focus:outline-none"
        />

        <p className="mt-4 text-sm text-gray-600">目標の長さ</p>
        <div className="mt-1 flex flex-wrap gap-2">
          {[15, 30, 60, 90].map((sec) => (
            <button
              key={sec}
              type="button"
              onClick={() => setTargetSeconds(sec)}
              className={`rounded-full px-4 py-2 text-sm font-medium transition ${
                targetSeconds === sec
                  ? "bg-indigo-600 text-white"
                  : "bg-gray-100 text-gray-700 active:bg-gray-200"
              }`}
            >
              {sec}秒
            </button>
          ))}
          <button
            type="button"
            onClick={() => setTargetSeconds(-1)}
            className={`rounded-full px-4 py-2 text-sm font-medium transition ${
              targetSeconds === -1
                ? "bg-indigo-600 text-white"
                : "bg-gray-100 text-gray-700 active:bg-gray-200"
            }`}
          >
            カスタム
          </button>
        </div>
        {targetSeconds === -1 && (
          <div className="mt-2 flex items-center gap-2">
            <input
              type="number"
              min={5}
              max={600}
              value={customSeconds}
              onChange={(e) => setCustomSeconds(e.target.value)}
              placeholder="60"
              className="w-24 rounded-lg border border-gray-300 px-3 py-2 text-base focus:border-indigo-500 focus:outline-none"
            />
            <span className="text-sm text-gray-600">秒（5〜600秒）</span>
          </div>
        )}

        <p className="mt-4 text-sm text-gray-600">編集スタイル</p>
        <div className="mt-1 space-y-1">
          {STYLE_OPTIONS.map((opt) => (
            <label key={opt.value} className="flex items-center gap-2 py-1.5">
              <input
                type="radio"
                name="style"
                checked={style === opt.value}
                onChange={() => setStyle(opt.value)}
                className="h-4 w-4 accent-indigo-600"
              />
              <span className="text-base">{opt.label}</span>
            </label>
          ))}
        </div>

        <label className="mt-3 flex items-center gap-2 py-1.5">
          <input
            type="checkbox"
            checked={keepAudio}
            onChange={(e) => setKeepAudio(e.target.checked)}
            className="h-4 w-4 accent-indigo-600"
          />
          <span className="text-base">元の音声を残す</span>
        </label>

        <p className="mt-2 text-xs text-gray-500">
          編集設定のサーバーへの反映は次のフェーズで対応予定です
        </p>
      </section>

      {error && (
        <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
      )}

      <button type="button" onClick={start} disabled={!canStart} className={`${PRIMARY_BTN} mt-6`}>
        {waiting
          ? uploaded
            ? "解析を準備中…"
            : "送信完了を待っています…"
          : "編集を開始"}
      </button>
      {!uploaded && !waiting && (
        <p className="mt-2 text-center text-xs text-gray-500">
          サーバーへの送信が終わってから解析を始めます
        </p>
      )}
    </main>
  );
}
