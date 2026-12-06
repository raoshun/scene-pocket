import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import HomePage from "./pages/HomePage";
import UploadPage from "./pages/UploadPage";
import ProgressPage from "./pages/ProgressPage";
import ScenesPage from "./pages/ScenesPage";
import ResultPage from "./pages/ResultPage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/upload" element={<UploadPage />} />
        <Route path="/projects/:projectId/jobs/:jobId" element={<ProgressPage />} />
        <Route path="/projects/:projectId/scenes" element={<ScenesPage />} />
        <Route path="/projects/:projectId/result" element={<ResultPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
