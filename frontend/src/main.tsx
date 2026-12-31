import "@fontsource/geist/latin-400.css";
import "@fontsource/geist/latin-500.css";
import "@fontsource/geist-mono/latin-400.css";
import "./index.css";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, StrictMode, Suspense, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from "react-router";
import { Announcements } from "./Announcements";
import { ApiError } from "./api";
import { BranchProvider, useMe } from "./hooks";
import { Account } from "./pages/Account";
import { ConfirmEmail, Login, ResetPassword, Signup } from "./pages/Auth";
import { Branches } from "./pages/Branches";
import { Checkin } from "./pages/Checkin";
import { Coaches, CoachProfile } from "./pages/Coaches";
import { Home } from "./pages/Home";
import { Packages } from "./pages/Packages";
import { Pay } from "./pages/Pay";
import { Payments, Receipt } from "./pages/Payments";
import { Private } from "./pages/Private";
import { PrivateManage } from "./pages/PrivateManage";
import { Profile } from "./pages/Profile";
import { Reminders } from "./pages/Reminders";
import { Schedule } from "./pages/Schedule";
import { Intro, Welcome } from "./pages/Welcome";
import { ErrorNote } from "./ui";

// Kode admin (termasuk pembaca QR) hanya diunduh oleh admin.
const Admin = lazy(() => import("./admin"));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: (count, error) =>
        count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
    },
  },
});

function Guard({ area }: { area: "guest" | "member" | "admin" }) {
  const { data: me, isPending, error } = useMe();
  if (isPending) return null;
  if (error)
    return (
      <div className="p-6">
        <ErrorNote error={error} />
      </div>
    );
  const home = me && (me.role === "member" ? "/" : "/admin");
  if (area === "guest") return home ? <Navigate to={home} replace /> : <Outlet />;
  if (!me) return <Navigate to="/welcome" replace />;
  if ((me.role === "member") !== (area === "member")) return <Navigate to={home ?? "/"} replace />;
  return area === "member" ? (
    <>
      <Outlet />
      <Announcements />
    </>
  ) : (
    <Suspense>
      <Outlet />
    </Suspense>
  );
}

/** Setiap layar baru mulai dari atas. */
function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    // Tanpa kurung kurawal, nilai balik scrollTo (Promise di Chrome baru) dianggap pembersih.
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

const root = document.getElementById("root");
if (!root) throw new Error("Elemen #root tidak ditemukan");
createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BranchProvider>
        <BrowserRouter>
          <ScrollToTop />
          <Routes>
            <Route element={<Guard area="guest" />}>
              <Route path="/intro" element={<Intro />} />
              <Route path="/welcome" element={<Welcome />} />
              <Route path="/login" element={<Login />} />
            </Route>
            {/* Di luar penjaga: layar terakhirnya tampil setelah akun jadi. */}
            <Route path="/signup" element={<Signup />} />
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/confirm-email" element={<ConfirmEmail />} />
            <Route element={<Guard area="member" />}>
              <Route path="/" element={<Home />} />
              <Route path="/schedule" element={<Schedule />} />
              <Route path="/check-in" element={<Checkin />} />
              <Route path="/coaches" element={<Coaches />} />
              <Route path="/coaches/:id" element={<CoachProfile />} />
              <Route path="/profile" element={<Profile />} />
              <Route path="/packages" element={<Packages />} />
              <Route path="/private" element={<Private />} />
              <Route path="/private/:id" element={<PrivateManage />} />
              <Route path="/pay/:id" element={<Pay />} />
              <Route path="/payments" element={<Payments />} />
              <Route path="/payments/:id" element={<Receipt />} />
              <Route path="/reminders" element={<Reminders />} />
              <Route path="/branches" element={<Branches />} />
              <Route path="/account" element={<Account />} />
            </Route>
            <Route element={<Guard area="admin" />}>
              <Route path="/admin/*" element={<Admin />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </BranchProvider>
    </QueryClientProvider>
  </StrictMode>,
);
