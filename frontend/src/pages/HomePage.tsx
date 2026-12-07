import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { listProjects, type Project } from "../api/client";
import { formatDate } from "../lib/format";
import { CARD, PAGE_PADDING } from "../lib/styles";

// 動画ファイル名からプロジェクト名を作る（既存とかぶっている時は番号を付ける）
function projectNameFromFile(file: File, projects: Project[]): string {
  const base = (file.name.replace(/\.[^.]+$/, "") || "動画").slice(0, 200);
  const names = new Set(projects.map((p) => p.name));
  if (!names.has(base)) return base;
  let n = 2;
  let name = `${base} ${n}`;
  while (names.has(name)) {
    n += 1;
    name = `${base} ${n}`;
  }
  return name;
}

export default function HomePage() {
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listProjects()
      .then(setProjects)
      .catch((e: Error) => setError(e.message));
  }, []);

  const pickVideo = (file: File | undefined) => {
    if (!file) return;
    // Safari は写真ライブラリ由来の .mov などで MIME 型を空にすることがあるため拡張子でも判定する
    const isVideo =
      file.type.startsWith("video/") || /\.(mp4|mov|m4v|avi|mkv|3gp)$/i.test(file.name);
    if (!isVideo) {
      setError("動画ファイルを選択してください");
      return;
    }
    navigate("/upload", { state: { file, defaultName: projectNameFromFile(file, projects ?? []) } });
  };

  return (
    <main className={`mx-auto min-h-dvh max-w-md ${PAGE_PADDING} pb-10`}>
      <header className="flex items-center justify-between py-5">
        <h1 className="text-xl font-bold">ScenePocket</h1>
      </header>

      <p className="pb-4 text-center text-gray-600">動画をちょうどいい長さに</p>

      <input
        ref={fileInputRef}
        type="file"
        accept="video/*,video/quicktime"
        className="hidden"
        onChange={(e) => pickVideo(e.target.files?.[0])}
      />
      <button
        type="button"
        onClick={() => fileInputRef.current?.click()}
        className={`${CARD} flex min-h-44 w-full flex-col items-center justify-center gap-2 border-2 border-dashed border-indigo-300 text-indigo-600 transition active:bg-indigo-50`}
      >
        <span className="text-4xl leading-none">＋</span>
        <span className="text-lg font-semibold">動画を選択</span>
        <span className="text-sm text-gray-500">iPhoneの写真から選択</span>
      </button>

      {error && (
        <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
      )}

      <section className="mt-8">
        <h2 className="mb-3 text-sm font-semibold text-gray-700">最近のプロジェクト</h2>
        {projects === null && !error && <p className="text-sm text-gray-500">読み込み中…</p>}
        {projects !== null && projects.length === 0 && (
          <p className="text-sm text-gray-500">まだプロジェクトがありません。上のボタンから動画をえらんでください。</p>
        )}
        <ul className="space-y-3">
          {(projects ?? []).map((p) => (
            <li key={p.id}>
              <button
                type="button"
                onClick={() => navigate(`/projects/${p.id}/scenes`)}
                className={`${CARD} flex w-full items-center gap-3 p-3 text-left transition active:bg-gray-50`}
              >
                <div className="flex h-16 w-24 shrink-0 items-center justify-center rounded-lg bg-gray-200 text-xs text-gray-500">
                  サムネイル
                </div>
                <div className="min-w-0">
                  <p className="truncate font-medium">{p.name}</p>
                  <p className="text-sm text-gray-500">{formatDate(p.created_at)}</p>
                </div>
              </button>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
