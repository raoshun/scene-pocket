import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { listEditPlans, renderVideoUrl, type EditPlan } from "../api/client";
import { formatDuration } from "../lib/format";
import { CARD, PAGE_PADDING, PRIMARY_BTN, SECONDARY_BTN } from "../lib/styles";

const STYLE_LABELS: Record<string, string> = {
  auto: "自動おまかせ",
  highlight: "ハイライト",
  flow: "流れ重視",
};

export default function ResultPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const [plan, setPlan] = useState<EditPlan | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    let timer: number | undefined;

    const load = async (initial: boolean) => {
      try {
        const plans = await listEditPlans(projectId);
        if (cancelled) return;
        const latest = plans.length ? plans[0] : null;
        setPlan(latest);
        // 生成中は完了・失敗まで定期的に反映する
        const status = latest?.render_output?.status;
        if (status === "queued" || status === "rendering") {
          timer = window.setTimeout(() => void load(false), 5000);
        }
      } catch (e) {
        if (cancelled) return;
        if (initial) setError(e instanceof Error ? e.message : String(e));
      }
    };

    void load(true);
    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [projectId]);

  const output = plan?.render_output ?? null;

  return (
    <main className={`mx-auto min-h-dvh max-w-md ${PAGE_PADDING} pb-10`}>
      <header className="flex items-center justify-between py-4">
        <h1 className="text-lg font-bold">完成動画</h1>
        <Link to="/" className="text-sm text-indigo-600">
          ホーム
        </Link>
      </header>

      {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      {plan === undefined ? (
        <p className="mt-6 text-gray-500">読み込み中…</p>
      ) : plan === null ? (
        <div className="mt-6 text-center text-gray-500">
          <p>まだ動画が生成されていません。</p>
          <Link
            to={`/projects/${projectId}/scenes`}
            className={`${SECONDARY_BTN} mt-4 inline-block`}
          >
            シーン確認へ戻る
          </Link>
        </div>
      ) : (
        <>
          {(output === null || output.status === "queued" || output.status === "rendering") && (
            <p className="mt-6 text-center text-gray-500">
              {output === null
                ? "動画生成ジョブの投入を待っています…"
                : output.status === "queued"
                  ? "動画生成の出番を待っています…"
                  : "動画を生成しています。そのままお待ちください…"}
            </p>
          )}

          {output && output.status === "failed" && (
            <div className="mt-6 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
              <p>動画の生成に失敗しました。</p>
              {output.error_message && <p className="mt-1">{output.error_message}</p>}
              <p className="mt-2">シーン確認画面からもう一度生成を試行できます。</p>
            </div>
          )}

          {output?.status === "completed" && (
            <>
              <video
                className="mt-4 aspect-video w-full rounded-2xl bg-black"
                src={renderVideoUrl(output.id)}
                controls
                playsInline
              />
              <div className="mt-3 space-y-1 text-sm text-gray-600">
                <p>
                  再生時間{" "}
                  <span className="font-bold">
                    {formatDuration(
                      output.duration_seconds ??
                        plan.segments.reduce((s, x) => s + x.output_duration, 0),
                    )}
                  </span>
                  {output.size_bytes !== null && <> · {Math.round(output.size_bytes / (1024 * 1024))} MB</>}
                </p>
                <p>
                  {STYLE_LABELS[plan.editing_style] ?? plan.editing_style} · {plan.segments.length} 区間
                  {plan.model_name ? ` · ${plan.model_name}` : ""}
                </p>
              </div>
              <a
                className={`${PRIMARY_BTN} mt-4 block text-center`}
                href={renderVideoUrl(output.id)}
                download="scene-pocket.mp4"
              >
                動画を保存
              </a>
            </>
          )}

          <section className={`${CARD} mt-6 p-4`}>
            <h2 className="text-sm font-bold text-gray-800">編集プラン</h2>
            <p className="mt-1 text-xs text-gray-500">
              目標 {formatDuration(plan.target_duration)} · 採用 {plan.segments.length} 区間
            </p>
            <ol className="mt-3 space-y-2">
              {plan.segments.map((segment, i) => (
                <li key={segment.id} className="flex items-baseline gap-2 text-sm text-gray-700">
                  <span className="w-6 shrink-0 text-right text-gray-400">{i + 1}.</span>
                  <span className="shrink-0 tabular-nums text-gray-500">
                    {formatDuration(segment.source_start)}–{formatDuration(segment.source_end)}
                  </span>
                  {segment.reason && <span className="truncate">{segment.reason}</span>}
                </li>
              ))}
            </ol>
          </section>
        </>
      )}

      <div className="mt-6 space-y-3">
        <Link to={`/projects/${projectId}/scenes`} className={SECONDARY_BTN}>
          シーンを確認し直す
        </Link>
      </div>
    </main>
  );
}
