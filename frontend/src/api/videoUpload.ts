// 設定画面を表示している間に動画の転送を済ませるための管理。
// 画面が開いた時点で送信を始め、「編集を開始」で同じ動画をもう一度送らないようにする。
import {
  createProject,
  deleteProject,
  isAbortError,
  uploadVideo,
  type Video,
} from "./client";

export type UploadStatus = "uploading" | "done" | "failed";

export interface UploadSnapshot {
  status: UploadStatus;
  percent: number;
  error: string | null;
}

// React StrictMode の二度目のマウントで作りかけのプロジェクトを消さないよう、放棄は少し遅らせる
const ABANDON_DELAY_MS = 300;

let current: VideoUpload | null = null;

export class VideoUpload {
  readonly projectName: string;
  readonly file: File;

  projectId: string | null = null;

  private snapshot: UploadSnapshot = { status: "uploading", percent: 0, error: null };
  private listeners = new Set<() => void>();
  private waiters: (() => void)[] = [];
  private controller: AbortController | null = null;
  private abandonTimer: number | null = null;
  private uploaded: Video | null = null;
  private analysisStarted = false;
  private abandoned = false;

  private constructor(projectName: string, file: File) {
    this.projectName = projectName;
    this.file = file;
  }

  // 同じ動画の送信が既にあればそれを使い、なければ新しいプロジェクトを作って送信を始める
  static ensure(projectName: string, file: File): VideoUpload {
    if (current && current.matches(file)) {
      return current;
    }
    const task = new VideoUpload(projectName, file);
    current = task;
    void task.run();
    return task;
  }

  getSnapshot = (): UploadSnapshot => this.snapshot;

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  // アップロード済みの動画になるまで待つ。「編集を開始」から押した場合にここで完了を待つ
  async waitUntilUploaded(): Promise<Video> {
    for (;;) {
      if (this.snapshot.status === "done" && this.uploaded) {
        return this.uploaded;
      }
      if (this.snapshot.status === "failed") {
        throw new Error(this.snapshot.error ?? "アップロードに失敗しました");
      }
      await new Promise<void>((resolve) => this.waiters.push(resolve));
    }
  }

  // 失敗した送信を同じプロジェクトでやり直す
  retry(): void {
    if (this.snapshot.status === "uploading") {
      return;
    }
    void this.run();
  }

  // 解析を頼んだプロジェクトは画面を離れても残す
  markAnalysisStarted(): void {
    this.analysisStarted = true;
  }

  // 画面を離れた。作りかけのプロジェクトを残さないように送信を中止する
  scheduleAbandon(): void {
    this.cancelScheduledAbandon();
    this.abandonTimer = window.setTimeout(() => {
      this.abandonTimer = null;
      void this.abandon();
    }, ABANDON_DELAY_MS);
  }

  cancelScheduledAbandon(): void {
    if (this.abandonTimer !== null) {
      window.clearTimeout(this.abandonTimer);
      this.abandonTimer = null;
    }
  }

  private matches(file: File): boolean {
    return (
      this.file.name === file.name &&
      this.file.size === file.size &&
      this.file.lastModified === file.lastModified
    );
  }

  private async run(): Promise<void> {
    this.set({ status: "uploading", percent: 0, error: null });
    try {
      if (!this.projectId) {
        const project = await createProject(this.projectName);
        this.projectId = project.id;
        // 待っている間に画面を離れていたら、作ってしまったプロジェクトを消す
        if (this.abandoned) {
          await deleteProject(project.id).catch(() => undefined);
          return;
        }
      }
      this.controller = new AbortController();
      this.uploaded = await uploadVideo(
        this.projectId,
        this.file,
        (percent) => this.set({ percent }),
        { signal: this.controller.signal },
      );
      this.set({ status: "done", percent: 100 });
    } catch (error) {
      if (isAbortError(error)) {
        return;
      }
      const message = error instanceof Error ? error.message : String(error);
      this.set({ status: "failed", error: message });
    }
  }

  private async abandon(): Promise<void> {
    this.abandoned = true;
    if (current === this) {
      current = null;
    }
    this.controller?.abort();
    if (this.analysisStarted || !this.projectId) {
      return;
    }
    await deleteProject(this.projectId).catch(() => undefined);
  }

  private set(next: Partial<UploadSnapshot>): void {
    this.snapshot = { ...this.snapshot, ...next };
    for (const listener of this.listeners) {
      listener();
    }
    const waiters = this.waiters;
    this.waiters = [];
    for (const resolve of waiters) {
      resolve();
    }
  }
}
