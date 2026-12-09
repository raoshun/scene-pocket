// ScenePocket API クライアント
// 型はバックエンドのレスポンススキーマ（backend/app/schemas）に対応させる

export type VideoStatus = "pending" | "analyzing" | "analyzed" | "failed";
export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";

export interface Project {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
}

export interface Video {
  id: string;
  project_id: string;
  original_filename: string;
  status: VideoStatus;
  duration_seconds: number | null;
  width: number | null;
  height: number | null;
  size_bytes: number | null;
  created_at: string;
}

export interface Job {
  id: string;
  task_name: string;
  status: JobStatus;
  progress: number;
  step: string | null;
  message: string | null;
  error: string | null;
  resource_type: string | null;
  resource_id: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface Scene {
  id: string;
  index: number;
  start_seconds: number;
  end_seconds: number;
  thumbnail_key: string | null;
  description: string | null;
  event_value: number | null;
  confidence: number | null;
}

export interface AnalyzeResult {
  job_id: string;
  video_id: string;
}

export type EditingStyle = "auto" | "highlight" | "flow";
export type RenderOutputStatus = "queued" | "rendering" | "completed" | "failed";

export interface EditSegment {
  id: string;
  order_index: number;
  scene_id: string | null;
  source_start: number;
  source_end: number;
  output_duration: number;
  reason: string | null;
}

export interface RenderOutput {
  id: string;
  status: RenderOutputStatus;
  duration_seconds: number | null;
  size_bytes: number | null;
  error_message: string | null;
  created_at: string;
}

export interface EditPlan {
  id: string;
  video_id: string;
  target_duration: number;
  editing_style: EditingStyle;
  model_name: string | null;
  created_at: string;
  segments: EditSegment[];
  render_output: RenderOutput | null;
}

export interface EditPlanAccepted {
  job_id: string;
  edit_plan_id: string;
}

const JSON_HEADERS = { "Content-Type": "application/json" };

// iOS のブラウザは、アイドル後の 1 本目のリクエストが古い keep-alive
// 接続に当たってネットワークエラーになることがある（"Load failed" など）。
// GET と違い POST は自動再送されないため、こちらで 1 度だけ再試行する。
const NETWORK_RETRY_DELAY_MS = 400;

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function fetchWithRetry(path: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(path, init);
  } catch {
    // 失敗した接続はプールから破棄されるので、少し待てば新しい接続で送れる
    await sleep(NETWORK_RETRY_DELAY_MS);
    return fetch(path, init);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetchWithRetry(path, init);
  } catch (e) {
    const detail = e instanceof Error ? e.message : String(e);
    throw new Error(`サーバーに接続できませんでした（${detail}）。接続状況を確認して再試行してください`);
  }
  if (!res.ok) {
    let detail = "";
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // レスポンス本文がない場合は HTTP ステータスで表示する
    }
    throw new Error(detail || `リクエストに失敗しました（HTTP ${res.status}）`);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function listProjects(): Promise<Project[]> {
  return request<Project[]>("/api/projects");
}

export function createProject(name: string): Promise<Project> {
  return request<Project>("/api/projects", {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ name }),
  });
}

export function renameProject(projectId: string, name: string): Promise<Project> {
  return request<Project>(`/api/projects/${projectId}`, {
    method: "PATCH",
    headers: JSON_HEADERS,
    body: JSON.stringify({ name }),
  });
}

export function deleteProject(projectId: string): Promise<void> {
  return request<void>(`/api/projects/${projectId}`, { method: "DELETE" });
}

// iOS で画面がロックされると送信中のリクエストは中止される。
// アップロード中だけ画面スリープを抑止する（非対応ブラウザでは何もしない）
type WakeLockSentinelLike = { release: () => Promise<void> };
type WakeLockNavigator = Navigator & {
  wakeLock?: { request: (type: "screen") => Promise<WakeLockSentinelLike> };
};

export async function acquireScreenWakeLock(): Promise<() => void> {
  const nav = navigator as WakeLockNavigator;
  if (!nav.wakeLock) return () => {};
  try {
    const sentinel = await nav.wakeLock.request("screen");
    return () => {
      sentinel.release().catch(() => {});
    };
  } catch {
    return () => {};
  }
}

// XHR で動画をアップロードする（fetch ではアップロード進捗が取れないため）
// signal を渡すと送信の途中で中止できる。中止した場合は AbortError を返す。
export function uploadVideo(
  projectId: string,
  file: File,
  onProgress?: (percent: number) => void,
  options?: { signal?: AbortSignal },
): Promise<Video> {
  const signal = options?.signal;

  return new Promise((resolve, reject) => {
    let retried = false;
    let aborted = false;

    let current: XMLHttpRequest | null = null;

    const onAbort = () => {
      aborted = true;
      current?.abort();
      reject(new DOMException("アップロードを中止しました", "AbortError"));
    };
    signal?.addEventListener("abort", onAbort, { once: true });

    const send = () => {
      const form = new FormData();
      form.append("file", file, file.name);

      const xhr = new XMLHttpRequest();
      current = xhr;
      xhr.open("POST", `/api/projects/${projectId}/upload`);
      xhr.responseType = "json";
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) {
          onProgress(Math.round((e.loaded / e.total) * 100));
        }
      };
      xhr.onload = () => {
        signal?.removeEventListener("abort", onAbort);
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve((xhr.response as { video: Video }).video);
          return;
        }
        const detail =
          typeof xhr.response?.detail === "string" ? xhr.response.detail : "";
        reject(new Error(detail || `アップロードに失敗しました（HTTP ${xhr.status}）`));
      };
      xhr.onerror = () => {
        if (aborted) {
          return;
        }
        // 古い keep-alive 接続に当たった可能性があるので 1 度だけ送信からやり直す
        if (!retried) {
          retried = true;
          setTimeout(send, NETWORK_RETRY_DELAY_MS);
          return;
        }
        signal?.removeEventListener("abort", onAbort);
        reject(
          new Error(
            "アップロードの転送が途切れました。この画面を開いたまま（画面をロックせず）もう一度お試しください",
          ),
        );
      };
      xhr.onabort = () => {
        // abort() 自身が起こすイベント。signal 側の reject に任せる
        signal?.removeEventListener("abort", onAbort);
        reject(new DOMException("アップロードを中止しました", "AbortError"));
      };
      xhr.send(form);
    };

    if (signal?.aborted) {
      reject(new DOMException("アップロードを中止しました", "AbortError"));
      return;
    }
    send();
  });
}

export function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function analyzeProject(projectId: string): Promise<AnalyzeResult> {
  return request<AnalyzeResult>(`/api/projects/${projectId}/analyze`, {
    method: "POST",
  });
}

export function getJob(jobId: string): Promise<Job> {
  return request<Job>(`/api/jobs/${jobId}`);
}

export function listScenes(projectId: string): Promise<Scene[]> {
  return request<Scene[]>(`/api/projects/${projectId}/scenes`);
}

// 編集プラン生成＋動画生成のジョブを投入する（自動編集）
export function createEditPlan(
  projectId: string,
  targetDuration: number,
  editingStyle: EditingStyle = "auto",
  options?: { excludedSceneIds?: string[] },
): Promise<EditPlanAccepted> {
  return request<EditPlanAccepted>(`/api/projects/${projectId}/edit-plans`, {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({
      target_duration: targetDuration,
      editing_style: editingStyle,
      excluded_scene_ids: options?.excludedSceneIds ?? [],
    }),
  });
}

export function listEditPlans(projectId: string): Promise<EditPlan[]> {
  return request<EditPlan[]>(`/api/projects/${projectId}/edit-plans`);
}

// レンダリング済み動画をサーバー経由で再生するための URL
export function renderVideoUrl(outputId: string): string {
  return `/api/render-outputs/${outputId}/video`;
}

// ジョブ進捗の SSE 配信を開く（イベント: progress / done / error）
export function openJobEvents(jobId: string): EventSource {
  return new EventSource(`/api/jobs/${jobId}/events`);
}
