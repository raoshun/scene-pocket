import { Link, useParams } from "react-router-dom";
import { CARD, PAGE_PADDING, PRIMARY_BTN, SECONDARY_BTN } from "../lib/styles";

export default function ResultPage() {
  const { projectId } = useParams<{ projectId: string }>();

  return (
    <main className={`mx-auto min-h-dvh max-w-md ${PAGE_PADDING} pb-10`}>
      <header className="flex items-center justify-between py-4">
        <h1 className="text-lg font-bold">完成動画</h1>
        <Link to="/" className="text-sm text-indigo-600">
          ホーム
        </Link>
      </header>

      <div className="flex aspect-video w-full items-center justify-center rounded-2xl bg-gray-900 text-gray-500">
        <p className="px-6 text-center text-sm">動画生成は次のフェーズで実装予定です</p>
      </div>

      <div className={`${CARD} mt-4 p-4 text-sm text-gray-600`}>
        解析済みのシーンに基づく動画の自動生成（切り出し・結合・書き出し）は、現在開発中です。
        シーン確認画面では採用・不採用の確認ができます。
      </div>

      <div className="mt-6 space-y-3">
        <Link to={`/projects/${projectId}/scenes`} className={SECONDARY_BTN}>
          編集プランを修正
        </Link>
        <Link to="/upload" className={`${PRIMARY_BTN} opacity-50 pointer-events-none`}>
          別の長さで作成（準備中）
        </Link>
      </div>
    </main>
  );
}
