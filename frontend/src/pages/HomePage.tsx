import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  deleteProject,
  listProjects,
  renameProject,
  type Project,
} from "../api/client";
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

  // プロジェクト管理シート（⋯ボタンから開く）
  const [menuFor, setMenuFor] = useState<Project | null>(null);
  const [sheetMode, setSheetMode] = useState<"menu" | "rename" | "confirmDelete">("menu");
  const [renameValue, setRenameValue] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    listProjects()
      .then(setProjects)
      .catch((e: Error) => setError(e.message));
  }, []);

  const openMenu = (project: Project) => {
    setMenuFor(project);
    setSheetMode("menu");
    setRenameValue(project.name);
    setError(null);
  };

  const closeMenu = () => {
    if (busy) return;
    setMenuFor(null);
  };

  const submitRename = async () => {
    if (!menuFor || busy) return;
    const name = renameValue.trim();
    if (name.length === 0) {
      setError("プロジェクト名を入力してください");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await renameProject(menuFor.id, name);
      setProjects((list) => (list ?? []).map((p) => (p.id === updated.id ? updated : p)));
      setMenuFor(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "名前の変更に失敗しました");
    } finally {
      setBusy(false);
    }
  };

  const removeProject = async () => {
    if (!menuFor || busy) return;
    setBusy(true);
    setError(null);
    try {
      await deleteProject(menuFor.id);
      setProjects((list) => (list ?? []).filter((p) => p.id !== menuFor.id));
      setMenuFor(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "削除に失敗しました");
    } finally {
      setBusy(false);
    }
  };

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
            <li key={p.id} className="flex items-stretch gap-2">
              <button
                type="button"
                onClick={() => navigate(`/projects/${p.id}/scenes`)}
                className={`${CARD} flex min-w-0 flex-1 items-center gap-3 p-3 text-left transition active:bg-gray-50`}
              >
                <div className="flex h-16 w-24 shrink-0 items-center justify-center rounded-lg bg-gray-200 text-xs text-gray-500">
                  サムネイル
                </div>
                <div className="min-w-0">
                  <p className="truncate font-medium">{p.name}</p>
                  <p className="text-sm text-gray-500">{formatDate(p.created_at)}</p>
                </div>
              </button>
              <button
                type="button"
                aria-label={`${p.name} のメニュー`}
                onClick={() => openMenu(p)}
                className={`${CARD} flex w-11 shrink-0 items-center justify-center text-xl text-gray-500 transition active:bg-gray-50`}
              >
                ⋯
              </button>
            </li>
          ))}
        </ul>
      </section>

      {menuFor && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/40"
          onClick={closeMenu}
        >
          <div
            className="w-full max-w-md rounded-t-2xl bg-white px-4 pb-8 pt-5"
            onClick={(e) => e.stopPropagation()}
          >
            <p className="truncate text-center text-sm text-gray-500">{menuFor.name}</p>

            {sheetMode === "menu" && (
              <div className="mt-4 space-y-2">
                <button
                  type="button"
                  onClick={() => setSheetMode("rename")}
                  className="min-h-12 w-full rounded-xl bg-gray-100 text-base font-medium text-gray-800 active:bg-gray-200"
                >
                  名前を変更
                </button>
                <button
                  type="button"
                  onClick={() => setSheetMode("confirmDelete")}
                  className="min-h-12 w-full rounded-xl bg-red-50 text-base font-medium text-red-600 active:bg-red-100"
                >
                  削除
                </button>
                <button
                  type="button"
                  onClick={closeMenu}
                  className="min-h-12 w-full rounded-xl text-base text-gray-600 active:bg-gray-100"
                >
                  キャンセル
                </button>
              </div>
            )}

            {sheetMode === "rename" && (
              <div className="mt-4">
                <input
                  type="text"
                  value={renameValue}
                  maxLength={200}
                  onChange={(e) => setRenameValue(e.target.value)}
                  className="w-full rounded-lg border border-gray-300 px-3 py-2 text-base focus:border-indigo-500 focus:outline-none"
                />
                <div className="mt-3 flex gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={submitRename}
                    className="min-h-12 flex-1 rounded-xl bg-indigo-600 text-base font-medium text-white disabled:opacity-50"
                  >
                    保存
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => setSheetMode("menu")}
                    className="min-h-12 flex-1 rounded-xl bg-gray-100 text-base text-gray-700 disabled:opacity-50"
                  >
                    キャンセル
                  </button>
                </div>
              </div>
            )}

            {sheetMode === "confirmDelete" && (
              <div className="mt-4">
                <p className="text-sm text-gray-700">
                  「{menuFor.name}」を削除しますか？
                  アップロードした動画と解析結果も一緒に削除され、元に戻せません。
                </p>
                <div className="mt-3 flex gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={removeProject}
                    className="min-h-12 flex-1 rounded-xl bg-red-600 text-base font-medium text-white disabled:opacity-50"
                  >
                    削除する
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => setSheetMode("menu")}
                    className="min-h-12 flex-1 rounded-xl bg-gray-100 text-base text-gray-700 disabled:opacity-50"
                  >
                    やめる
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </main>
  );
}
