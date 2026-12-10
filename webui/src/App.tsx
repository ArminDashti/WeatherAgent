import { Route, Routes, useLocation, type Location } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AccountPage } from "./pages/AccountPage";
import { MyAccountPage } from "./pages/MyAccountPage";
import { CityPage } from "./pages/CityPage";
import { ForecastPage } from "./pages/ForecastPage";
import { HomePage } from "./pages/HomePage";
import { MapPage } from "./pages/MapPage";
import { PlacePage } from "./pages/PlacePage";

export default function App() {
  const location = useLocation();

  // Sign-in/sign-up is a modal route: /account renders over the page the
  // user came from (passed as router state by the sidebar entry), or over
  // the map when /account is visited directly (bookmark, guest redirect).
  const backgroundState = (location.state as { backgroundLocation?: Location } | null)?.backgroundLocation;
  const hasBackground = backgroundState != null && backgroundState.pathname !== "/account";
  const modalOpen = location.pathname === "/account";
  const backgroundLocation: Location = hasBackground
    ? backgroundState
    : modalOpen
      ? { pathname: "/", search: "", hash: "", state: null, key: "account-background" }
      : location;
  const backgroundPath = hasBackground
    ? `${backgroundState.pathname}${backgroundState.search ?? ""}${backgroundState.hash ?? ""}`
    : "/";

  return (
    <>
      <Routes location={backgroundLocation}>
        <Route element={<Layout />}>
          <Route index element={<HomePage />} />
          <Route path="map" element={<MapPage />} />
          <Route path="forecast" element={<ForecastPage />} />
          <Route path="location" element={<PlacePage />} />
          <Route path="cities/:slug" element={<CityPage />} />
          <Route path="my-account" element={<MyAccountPage />} />
        </Route>
      </Routes>
      {modalOpen ? (
        <Routes>
          <Route path="/account" element={<AccountPage backgroundPath={backgroundPath} />} />
        </Routes>
      ) : null}
    </>
  );
}
