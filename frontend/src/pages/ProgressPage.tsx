import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { getJob, openJobEvents, type Job } from "../api/client";
import { CARD, PAGE_PADDING, SECONDARY_BTN } from "../lib/styles";

// docs/ui.md の6ステップ
const STEPS = [
  "アップロード",
  "動画情報解析",
  "シーン検出",
  "映像内容の理解",
  "編集プラン生成",
  "動画生成",
] as const;

// ワーカー/パイプラインのステップ名 → 表示ステップの番号
// isRender（自動編集ジョブ）は解析ステップまで完了済みのため 5〜6 番目から始まる
function stepIndexFromJob(job: Job, isRender: boolean): number {
  if (job.status === "succeeded") return STEPS.length - 1;
  const step = job.step ?? "";
  if (step.includes("編集プラン")) return 4;
  if (step.includes("動画生成")) return 5;
  if (isRender) return job.status === "queued" ? 4 : 5;
  if (step.includes("メタデータ") || step.includes("サムネイル")) return 1;
  if (step.includes("シーン検出")) return 2;
  if (step.includes("シーン解析") || step.includes("音声")) return 3;
  return job.status === "queued" ? 0 : 1;
}

function StatusIcon({ state }: { state: "done" | "active" | "todo" }) {
  if (state === "done") return <span className="text-emerald-500">✓</span>;
  if (state === "active")
    return (
      <span
        className="inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-indigo-500 border-t-transparent"
        aria-label="処理中"
      />
    );
  return <span className="inline-block h-3.5 w-3.5 rounded-full border-2 border-gray-300" />;
}

export default function ProgressPage() {
  const { projectId, jobId } = useParams<{ projectId: string; jobId: string }>();
  const navigate = useNavigate();
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const navigatedRef = useRef(false);

  useEffect(() => {
    if (!jobId) return;
    let closed = false;

    const handleJob = (next: Job) => {
      if (closed) return;
      setJob(next);
    };

    const source = openJobEvents(jobId);
    source.addEventListener("progress", (e) => handleJob(JSON.parse((e as MessageEvent).data)));
    source.addEventListener("done", (e) => handleJob(JSON.parse((e as MessageEvent).data)));
    source.onerror = () => {
      // SSE が切れた際はポーリングにフォールバックする
      if (closed) return;
      const timer = window.setInterval(async () => {
        try {
          const next = await getJob(jobId);
          handleJob(next);
          if (["succeeded", "failed", "cancelled"].includes(next.status)) {
            window.clearInterval(timer);
          }
        } catch {
          // 一時的な通信エラーは無視して再試行する
        }
      }, 3000);
      source.close();
    };

    // 初回は現在の状態を直接取りに行く（接続前に完了していた場合に備える）
    getJob(jobId).then(handleJob).catch((e: Error) => !closed && setError(e.message));

    return () => {
      closed = true;
      source.close();
    };
  }, [jobId, navigate, projectId]);

  // 完了時の遷移先はジョブ種別による（解析→シーン確認、自動編集→完成動画）
  const isRender = job?.task_name === "worker.render_video";
  useEffect(() => {
    if (job?.status === "succeeded" && !navigatedRef.current && projectId) {
      navigatedRef.current = true;
      const to = isRender ? `/projects/${projectId}/result` : `/projects/${projectId}/scenes`;
      navigate(to, { replace: true });
    }
  }, [job, isRender, navigate, projectId]);

  const active = job ? stepIndexFromJob(job, isRender) : 0;
  const failed = job?.status === "failed" || job?.status === "cancelled";

  return (
    <main className={`mx-auto min-h-dvh max-w-md ${PAGE_PADDING} pb-10`}>
      <header className="py-4">
        <Link to="/" className="text-sm text-indigo-600">
          ← ホーム
        </Link>
      </header>

      <h1 className="text-lg font-bold">
        {failed ? "処理に失敗しました" : isRender ? "動画を生成しています" : "編集しています"}
      </h1>

      <div className="mt-4 h-3 w-full overflow-hidden rounded-full bg-gray-200">
        <div
          className={`h-full rounded-full transition-all duration-700 ${failed ? "bg-red-500" : "bg-indigo-600"}`}
          style={{ width: `${Math.min(100, Math.max(0, job?.progress ?? 0))}%` }}
        />
      </div>
      <p className="mt-1 text-right text-sm text-gray-500">
        {job ? `${Math.round(job.progress)}%` : "準備中…"}
      </p>

      <section className={`${CARD} mt-4 p-4`}>
        <ol className="space-y-3">
          {STEPS.map((label, i) => {
            const state = failed
              ? i < active
                ? "done"
                : i === active
                  ? "todo"
                  : "todo"
              : i < active || job?.status === "succeeded"
                ? "done"
                : i === active
                  ? "active"
                  : "todo";
            return (
              <li key={label} className="flex items-center gap-3">
                <span className="flex w-5 justify-center">
                  <StatusIcon state={state} />
                </span>
                <span
                  className={
                    state === "todo"
                      ? "text-gray-400"
                      : state === "active"
                        ? "font-semibold text-indigo-700"
                        : "text-gray-800"
                  }
                >
                  {label}
                </span>
              </li>
            );
          })}
        </ol>
        {job?.message && !failed && (
          <p className="mt-3 border-t border-gray-100 pt-3 text-sm text-gray-500">
            {job.message}
          </p>
        )}
      </section>

      {error && <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      {failed && (
        <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          {job?.error || "エラーが発生しました。時間をおいてもう一度お試しください。"}
        </p>
      )}

      <p className="mt-6 text-center text-xs text-gray-500">
        ブラウザを閉じてもサーバーでの処理は継続します。
        <br />
        完了後はホームのプロジェクトから結果を確認できます。
      </p>

      {failed && (
        <button type="button" onClick={() => navigate("/")} className={`${SECONDARY_BTN} mt-6`}>
          ホームに戻る
        </button>
      )}
    </main>
  );
}
