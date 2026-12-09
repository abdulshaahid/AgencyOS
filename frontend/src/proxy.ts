import { NextResponse, type NextRequest } from "next/server";

const SESSION_COOKIE = "aos_session";

/** Cheap edge guard: bounce visitors without a session cookie to /login.
 *  The real authorization happens in Django on every API call. */
export function proxy(request: NextRequest) {
  const hasSession = request.cookies.has(SESSION_COOKIE);
  const { pathname, search } = request.nextUrl;

  // /login stays reachable even with a cookie: the cookie may be stale.
  // /verify/<code> is the public certificate check printed as a QR code.
  // /pay/<token> is a customer's payment page; /portal is the customer portal, which has its own sign-in.
  if (pathname === "/login" || pathname.startsWith("/verify/") || pathname.startsWith("/pay/")
    || pathname === "/portal" || pathname.startsWith("/portal/")) return NextResponse.next();
  if (!hasSession) {
    const url = new URL("/login", request.url);
    if (pathname !== "/") url.searchParams.set("next", pathname + search);
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|ico|webp)$).*)"],
};
