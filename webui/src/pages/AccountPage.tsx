import { useNavigate } from "react-router-dom";
import { AuthModal } from "../components/AuthModal";

/**
 * /account is the sign-in / sign-up modal route: App renders it over the
 * background page (the page the user was on, or the map for a direct visit).
 * Closing returns to that background page. Signed-in users who land here
 * are redirected by AuthModal to /my-account.
 */
export function AccountPage({ backgroundPath }: { backgroundPath: string }) {
  const navigate = useNavigate();
  return <AuthModal onClose={() => navigate(backgroundPath)} />;
}
