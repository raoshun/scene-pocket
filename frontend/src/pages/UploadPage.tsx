import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  acquireScreenWakeLock,
  analyzeProject,
  createProject,
  uploadVideo,
} from "../api/client";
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

// 動画要素のメタデータ（長さ・解像度）をローカルから読む
function useVideoMeta(file: File | null) {
  const url = useMemo(() => (file ? URL.createObjectURL(file) : null), [file]);
  const [meta, setMeta] = useState<{ duration: number; width: number; height: number } | null>(
    null,
  );

  useEffect(() => {
    if (!url) return;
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
    video.src = url;
    return () => {
      video.removeEventListener("loadedmetadata", onLoaded);
      URL.revokeObjectURL(url);
    };
  }, [url]);

  return { url, meta };
}

export default function UploadPage() {
  const navigate = useNavigate();
  const state = (useLocation().state ?? {}) as LocationState;
  const file = state.file ?? null;
  const { url, meta } = useVideoMeta(file);

  const [name, setName] = useState(state.defaultName ?? "");
  const [targetSeconds, setTargetSeconds] = useState(30);
  const [customSeconds, setCustomSeconds] = useState("");
  const [style, setStyle] = useState<Style>("auto");
  const [keepAudio, setKeepAudio] = useState(true);

  const [busy, setBusy] = useState(false);
  const [uploadPercent, setUploadPercent] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  // リトライ時に前の試行で作ったプロジェクトを再利用する（空プロジェクトの残骸を防ぐ）
  const projectRef = useRef<{ id: string } | null>(null);

  useEffect(() => {
    if (!file) navigate("/", { replace: true });
  }, [file, navigate]);

  if (!file) return null;

  const resolvedTarget =
    targetSeconds === -1 ? Math.round(Number(customSeconds)) : targetSeconds;
  const canStart =
    !busy && name.trim().length > 0 && resolvedTarget >= 5 && resolvedTarget <= 600;

  const start = async () => {
    if (!canStart) return;
    setBusy(true);
    setError(null);
    // 画面がロックされると送信中のアップロードは中止されるため、抑止を試みる
    const releaseWakeLock = await acquireScreenWakeLock();
    try {
      const project = projectRef.current ?? (await createProject(name.trim()));
      projectRef.current = project;
      await uploadVideo(project.id, file, setUploadPercent);
      const result = await analyzeProject(project.id);
      navigate(`/projects/${project.id}/jobs/${result.job_id}`, { replace: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : "開始に失敗しました");
      setBusy(false);
    } finally {
      releaseWakeLock();
    }
  };

  return (
    <main className={`mx-auto min-h-dvh max-w-md ${PAGE_PADDING} pb-10`}>
      <header className="py-4">
        <Link to="/" className="text-sm text-indigo-600">
          ← ホーム
        </Link>
      </header>

      <div className="overflow-hidden rounded-2xl bg-black">
        {url && <video src={url} controls playsInline className="max-h-64 w-full" />}
      </div>

      <section className={`${CARD} mt-4 p-4`}>
        <h2 className="text-sm font-semibold text-gray-700">動画情報</h2>
        <dl className="mt-2 space-y-1 text-sm text-gray-700">
          <div className="flex justify-between">
            <dt className="text-gray-500">ファイル名</dt>
            <dd className="max-w-[60%] truncate">{file.name}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500">長さ</dt>
            <dd>{formatDuration(meta?.duration)}</dd>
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
        {file.size > 100 * 1024 * 1024 && (
          <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-700">
            ファイルが大きいためアップロードに数分かかることがあります。
            完了までこの画面を開いたままにしてください（画面ロックやアプリ切り替えで中断されます）。
          </p>
        )}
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
        {busy
          ? uploadPercent !== null && uploadPercent < 100
            ? `アップロード中… ${uploadPercent}%`
            : "解析を準備中…"
          : "編集を開始"}
      </button>
    </main>
  );
}
