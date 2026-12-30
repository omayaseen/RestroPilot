import { lazy, Suspense } from "react";
import { Navbar } from "@/components/Navbar";
import { useAuth } from "@/features/auth/context/AuthContext";
import { isStaffUser } from "@/features/auth/utils/roleRouting";
import { DemoBanner } from "@/features/demo/components/DemoBanner";
import { MarketplaceHomePage } from "@/features/marketplace/components/MarketplaceHomePage";
import { matchPath, useRouter } from "@/lib/router";

const LoginPage = lazy(() =>
  import("@/features/auth/components/LoginPage").then((m) => ({ default: m.LoginPage })),
);
const RegisterPage = lazy(() =>
  import("@/features/auth/components/RegisterPage").then((m) => ({ default: m.RegisterPage })),
);
const CustomerProfilePage = lazy(() =>
  import("@/features/auth/components/CustomerProfilePage").then((m) => ({
    default: m.CustomerProfilePage,
  })),
);
const CheckoutPage = lazy(() =>
  import("@/features/marketplace/components/CheckoutPage").then((m) => ({
    default: m.CheckoutPage,
  })),
);
const OrderDetailPage = lazy(() =>
  import("@/features/marketplace/components/OrderDetailPage").then((m) => ({
    default: m.OrderDetailPage,
  })),
);
const OrderHistoryPage = lazy(() =>
  import("@/features/marketplace/components/OrderHistoryPage").then((m) => ({
    default: m.OrderHistoryPage,
  })),
);
const RestaurantDetailPage = lazy(() =>
  import("@/features/marketplace/components/RestaurantDetailPage").then((m) => ({
    default: m.RestaurantDetailPage,
  })),
);
const AdminApplicationsPage = lazy(() =>
  import("@/features/onboarding/components/AdminApplicationsPage").then((m) => ({
    default: m.AdminApplicationsPage,
  })),
);
const ApplicationStatusPage = lazy(() =>
  import("@/features/onboarding/components/ApplicationStatusPage").then((m) => ({
    default: m.ApplicationStatusPage,
  })),
);
const OwnerRegisterPage = lazy(() =>
  import("@/features/onboarding/components/OwnerRegisterPage").then((m) => ({
    default: m.OwnerRegisterPage,
  })),
);
const QrDineInPage = lazy(() =>
  import("@/features/qrOrdering/components/QrDineInPage").then((m) => ({
    default: m.QrDineInPage,
  })),
);
const CustomerReservationsPage = lazy(() =>
  import("@/features/reservations/components/CustomerReservationsPage").then((m) => ({
    default: m.CustomerReservationsPage,
  })),
);
const ReservationBookingPage = lazy(() =>
  import("@/features/reservations/components/ReservationBookingPage").then((m) => ({
    default: m.ReservationBookingPage,
  })),
);
const InviteAcceptPage = lazy(() =>
  import("@/features/staff/components/InviteAcceptPage").then((m) => ({
    default: m.InviteAcceptPage,
  })),
);
const RestaurantWorkspacePage = lazy(() =>
  import("@/features/staff/components/RestaurantWorkspacePage").then((m) => ({
    default: m.RestaurantWorkspacePage,
  })),
);
const SystemStatusCard = lazy(() =>
  import("@/features/system/components/SystemStatusCard").then((m) => ({
    default: m.SystemStatusCard,
  })),
);

function RouteFallback() {
  return (
    <div
      role="status"
      className="mx-auto max-w-md rounded-2xl border border-[#E2E8F0] bg-white py-14 text-center text-sm text-slate-500 shadow-xs"
    >
      Loading view...
    </div>
  );
}

export function App() {
  const { pathname } = useRouter();
  const { user, isAuthenticated, isLoading } = useAuth();
  const inviteMatch = matchPath("/invitations/:token", pathname);
  const reserveMatch = matchPath("/restaurants/:slug/reserve", pathname);
  const restaurantMatch = matchPath("/restaurants/:slug", pathname);
  const orderMatch = matchPath("/orders/:orderId", pathname);
  const qrDineMatch = matchPath("/dine/:qrToken", pathname);

  const isDedicatedShell =
    !isLoading &&
    ((pathname === "/workspace" && isAuthenticated && isStaffUser(user)) ||
      (pathname === "/admin/applications" && isAuthenticated && Boolean(user?.is_platform_admin)));

  const renderPage = () => {
    if (isLoading) {
      return <RouteFallback />;
    }
    if (inviteMatch?.token) {
      return <InviteAcceptPage token={inviteMatch.token} />;
    }
    if (qrDineMatch?.qrToken) {
      return <QrDineInPage qrToken={qrDineMatch.qrToken} />;
    }
    if (reserveMatch?.slug) {
      return <ReservationBookingPage slug={reserveMatch.slug} />;
    }
    if (restaurantMatch?.slug) {
      return <RestaurantDetailPage slug={restaurantMatch.slug} />;
    }
    if (orderMatch?.orderId) {
      return <OrderDetailPage orderId={orderMatch.orderId} />;
    }
    switch (pathname) {
      case "/login":
        return <LoginPage />;
      case "/register":
        return <RegisterPage />;
      case "/register-owner":
        return <OwnerRegisterPage />;
      case "/applications":
        return <ApplicationStatusPage />;
      case "/admin/applications":
        return <AdminApplicationsPage />;
      case "/workspace":
        return <RestaurantWorkspacePage />;
      case "/checkout":
        return <CheckoutPage />;
      case "/orders":
        return <OrderHistoryPage />;
      case "/reservations":
        return <CustomerReservationsPage />;
      case "/profile":
        return isAuthenticated ? <CustomerProfilePage /> : <LoginPage />;
      case "/status":
        return <SystemStatusCard />;
      case "/":
      default:
        return <MarketplaceHomePage />;
    }
  };

  if (isDedicatedShell) {
    return (
      <div className="min-h-screen bg-[#F8FAFC] text-slate-900">
        <DemoBanner />
        <Suspense fallback={<div className="p-10"><RouteFallback /></div>}>
          {renderPage()}
        </Suspense>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-slate-900">
      <DemoBanner />
      <Navbar />
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8">
        <Suspense fallback={<RouteFallback />}>{renderPage()}</Suspense>
      </main>
    </div>
  );
}

export default App;
