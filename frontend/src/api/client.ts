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

const JSON_HEADERS = { "Content-Type": "application/json" };

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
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

// XHR で動画をアップロードする（fetch ではアップロード進捗が取れないため）
export function uploadVideo(
  projectId: string,
  file: File,
  onProgress?: (percent: number) => void,
): Promise<Video> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file, file.name);

    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/projects/${projectId}/upload`);
    xhr.responseType = "json";
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) {
        onProgress(Math.round((e.loaded / e.total) * 100));
      }
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve((xhr.response as { video: Video }).video);
        return;
      }
      const detail =
        typeof xhr.response?.detail === "string" ? xhr.response.detail : "";
      reject(new Error(detail || `アップロードに失敗しました（HTTP ${xhr.status}）`));
    };
    xhr.onerror = () =>
      reject(new Error("アップロードに失敗しました。ネットワーク接続を確認してください"));
    xhr.send(form);
  });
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

// ジョブ進捗の SSE 配信を開く（イベント: progress / done / error）
export function openJobEvents(jobId: string): EventSource {
  return new EventSource(`/api/jobs/${jobId}/events`);
}
