import { Navigate, Route, Routes } from "react-router";
import { AppLayout } from "./components/AppLayout";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AuthPage } from "./pages/AuthPage";
import { Home } from "./pages/Home";
import { OnboardingPage } from "./pages/OnboardingPage";
import { RestaurantDetailPage } from "./pages/RestaurantDetailPage";
import { SavedPage } from "./pages/SavedPage";

function App() {
  return (
    <Routes>
      <Route path="/login" element={<AuthPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          <Route path="/onboarding" element={<OnboardingPage />} />
          <Route path="/" element={<Home />} />
          <Route path="/saved" element={<SavedPage />} />
          <Route path="/restaurants/:id" element={<RestaurantDetailPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;