"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { useOptionalAuth } from "@/components/auth/auth-provider";
import { LanguageSwitcher } from "@/components/i18n/language-provider";
import { ArrowRightIcon, ShieldIcon, UsersIcon } from "@/components/icons";
import { UPROAR_SPIN_BURST, UproarBurstMark } from "@/components/ui/uproar-marketing-hero";
import { ApiError, api } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const auth = useOptionalAuth();
  const [status, setStatus] = useState<"checking" | "ready" | "offline">("checking");

  const [adminUserId, setAdminUserId] = useState("admin");
  const [adminPassword, setAdminPassword] = useState("");
  const [adminBusy, setAdminBusy] = useState(false);
  const [adminError, setAdminError] = useState<string | null>(null);

  const [supUserId, setSupUserId] = useState("");
  const [supPassword, setSupPassword] = useState("");
  const [supBusy, setSupBusy] = useState(false);
  const [supError, setSupError] = useState<string | null>(null);

  const [authorUserId, setAuthorUserId] = useState("author");
  const [authorPassword, setAuthorPassword] = useState("");
  const [authorBusy, setAuthorBusy] = useState(false);
  const [authorError, setAuthorError] = useState<string | null>(null);

  const [reviewerUserId, setReviewerUserId] = useState("reviewer");
  const [reviewerPassword, setReviewerPassword] = useState("");
  const [reviewerBusy, setReviewerBusy] = useState(false);
  const [reviewerError, setReviewerError] = useState<string | null>(null);

  useEffect(() => {
    api
      .health()
      .then(() => setStatus("ready"))
      .catch(() => setStatus("offline"));
  }, []);

  const submitAdmin = async (event: FormEvent) => {
    event.preventDefault();
    if (adminBusy) return;
    setAdminBusy(true);
    setAdminError(null);
    try {
      const res = await api.authLogin({
        user_id: adminUserId.trim(),
        password: adminPassword,
        expected_role: "admin",
      });
      auth?.setUser(res.user);
      router.replace("/dashboard");
    } catch (cause) {
      setAdminError(cause instanceof ApiError ? cause.message : "Could not sign in as Admin.");
    } finally {
      setAdminBusy(false);
    }
  };

  const submitSupervisor = async (event: FormEvent) => {
    event.preventDefault();
    if (supBusy) return;
    setSupBusy(true);
    setSupError(null);
    try {
      const res = await api.authLogin({
        user_id: supUserId.trim(),
        password: supPassword,
        expected_role: "supervisor",
      });
      auth?.setUser(res.user);
      router.replace("/supervisor-portal");
    } catch (cause) {
      setSupError(cause instanceof ApiError ? cause.message : "Could not sign in as Supervisor.");
    } finally {
      setSupBusy(false);
    }
  };

  const submitAuthor = async (event: FormEvent) => {
    event.preventDefault();
    if (authorBusy) return;
    setAuthorBusy(true);
    setAuthorError(null);
    try {
      const res = await api.authLogin({
        user_id: authorUserId.trim(),
        password: authorPassword,
        expected_role: "author",
      });
      auth?.setUser(res.user);
      router.replace("/supervisor-portal");
    } catch (cause) {
      setAuthorError(cause instanceof ApiError ? cause.message : "Could not sign in as Author.");
    } finally {
      setAuthorBusy(false);
    }
  };

  const submitReviewer = async (event: FormEvent) => {
    event.preventDefault();
    if (reviewerBusy) return;
    setReviewerBusy(true);
    setReviewerError(null);
    try {
      const res = await api.authLogin({
        user_id: reviewerUserId.trim(),
        password: reviewerPassword,
        expected_role: "reviewer",
      });
      auth?.setUser(res.user);
      router.replace("/review");
    } catch (cause) {
      setReviewerError(cause instanceof ApiError ? cause.message : "Could not sign in as Reviewer.");
    } finally {
      setReviewerBusy(false);
    }
  };

  const signedInUser = auth?.user ?? null;

  return (
    <div className="app-canvas flex min-h-screen flex-col items-center justify-center px-4 py-10">
      <div className="w-full max-w-4xl">
        {/* DYNAMISM Poster Header */}
        <div className="mb-7 flex flex-col items-center justify-between gap-4 sm:flex-row">
          <div className="flex items-center gap-3">
            <span className="flex h-12 w-12 items-center justify-center rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white p-2 text-[#fb0000] shadow-[3px_3px_0_#0a0a0a]">
              <UproarBurstMark className="h-full w-full" />
            </span>
            <div>
              <p
                className="text-[24px] font-black uppercase leading-none tracking-[-0.03em] text-[#0a0a0a]"
                style={{ fontFamily: "'Archivo', sans-serif", fontStretch: "68%" }}
              >
                DYNAMISM<sup className="ml-0.5 text-[10px] font-semibold">®</sup>
              </p>
              <p className="mt-1 font-mono text-[10.5px] uppercase tracking-[0.14em] text-[#52525b]">
                Role-Based Local Transformation Workspace
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <LanguageSwitcher />
            <div className="flex items-center gap-2 rounded-full border border-[#d4d4d8] bg-white px-3.5 py-1.5 font-mono text-[11px] text-[#0a0a0a] shadow-card">
              <span
                className={`h-2 w-2 rounded-full ${
                  status === "ready" ? "bg-[#15803d]" : status === "offline" ? "bg-[#fb0000]" : "bg-[#b45309]"
                }`}
              />
              {status === "ready"
                ? "LOCAL API ONLINE"
                : status === "offline"
                  ? "LOCAL API OFFLINE"
                  : "CHECKING LOCAL API"}
            </div>
          </div>
        </div>

        {/* Active session switcher banner if already logged in */}
        {signedInUser ? (
          <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white px-5 py-4 shadow-[4px_4px_0_#0a0a0a]">
            <div>
              <p className="font-mono text-[10.5px] uppercase tracking-[0.16em] text-[#fb0000]">
                ACTIVE SESSION · {signedInUser.role.toUpperCase()}
              </p>
              <p className="mt-0.5 text-[15px] font-semibold text-[#0a0a0a]">
                Signed in as {signedInUser.name}{" "}
                <span className="font-mono text-xs font-normal text-[#52525b]">
                  ({signedInUser.emp_id} · @{signedInUser.user_id})
                </span>
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link
                href={
                  signedInUser.role === "reviewer"
                    ? "/review"
                    : signedInUser.role === "supervisor" || signedInUser.role === "author"
                      ? "/supervisor-portal"
                      : "/dashboard"
                }
                className="btn-primary text-xs"
              >
                Open{" "}
                {signedInUser.role === "reviewer"
                  ? "Reviewer Portal"
                  : signedInUser.role === "supervisor" || signedInUser.role === "author"
                    ? "Author / Supervisor Portal"
                    : "Admin Workspace"}
                <ArrowRightIcon size={14} />
              </Link>
              <button
                type="button"
                onClick={() => void auth?.logout()}
                className="btn-secondary text-xs"
              >
                Sign out
              </button>
            </div>
          </div>
        ) : null}

        {/* Two-card Role Login Grid in Uproar Poster Theme */}
        <div className="grid gap-5 md:grid-cols-2">
          {/* Card 1: Admin Login Card */}
          <section className="relative flex flex-col justify-between overflow-hidden rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white p-6 shadow-[4px_4px_0_#0a0a0a]">
            <div>
              <div className="flex items-center justify-between gap-2 border-b border-[#e4e4e7] pb-4">
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#0a0a0a] text-white">
                    <ShieldIcon size={17} />
                  </span>
                  <div>
                    <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-[#52525b]">
                      PORTAL 01 · FULL GOVERNANCE
                    </p>
                    <h1
                      className="text-[22px] font-black uppercase leading-none tracking-[-0.025em] text-[#0a0a0a]"
                      style={{ fontFamily: "'Archivo', sans-serif", fontStretch: "70%" }}
                    >
                      Admin Portal
                    </h1>
                  </div>
                </div>
                <span className="rounded bg-[#0a0a0a] px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                  ADMIN
                </span>
              </div>

              <p className="mt-3 text-[13px] leading-relaxed text-[#52525b]">
                Manage supervisors, Control Center security reviews, approvals, models, and all workspace deliverables.
              </p>

              <form onSubmit={(e) => void submitAdmin(e)} className="mt-4 space-y-3">
                <div>
                  <label className="label" htmlFor="admin-user-id">
                    Admin User ID
                  </label>
                  <input
                    id="admin-user-id"
                    type="text"
                    className="field"
                    value={adminUserId}
                    onChange={(e) => setAdminUserId(e.target.value)}
                    placeholder="admin"
                    autoComplete="username"
                    required
                  />
                </div>
                <div>
                  <label className="label" htmlFor="admin-password">
                    Password
                  </label>
                  <input
                    id="admin-password"
                    type="password"
                    className="field"
                    value={adminPassword}
                    onChange={(e) => setAdminPassword(e.target.value)}
                    placeholder="Enter admin password"
                    autoComplete="current-password"
                    required
                  />
                </div>

                {adminError ? (
                  <p className="rounded-lg border border-[#fecaca] bg-[#fff1f2] px-3 py-2 text-xs font-medium text-[#b91c1c]">
                    {adminError}
                  </p>
                ) : null}

                <button
                  type="submit"
                  disabled={adminBusy || status === "offline"}
                  className="btn-primary mt-2 w-full !py-2.5"
                >
                  {adminBusy ? "Signing in…" : "Sign in to Admin Portal"}
                  <ArrowRightIcon size={15} />
                </button>
              </form>
            </div>

            <div className="mt-5 flex items-center justify-between gap-2 rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-3 py-2 text-[11px] text-[#52525b]">
              <span>
                Local demo account: <code className="font-mono font-semibold text-[#0a0a0a]">admin</code> /{" "}
                <code className="font-mono font-semibold text-[#0a0a0a]">admin123</code>
              </span>
              <button
                type="button"
                onClick={() => {
                  setAdminUserId("admin");
                  setAdminPassword("admin123");
                }}
                className="font-mono text-[10.5px] font-semibold uppercase tracking-wider text-[#fb0000] hover:underline"
              >
                Fill
              </button>
            </div>
          </section>

          {/* Card 2: Supervisor Login Card */}
          <section className="relative flex flex-col justify-between overflow-hidden rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white p-6 shadow-[4px_4px_0_#fb0000]">
            <div>
              <div className="flex items-center justify-between gap-2 border-b border-[#e4e4e7] pb-4">
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#fb0000] text-white">
                    <UsersIcon size={17} />
                  </span>
                  <div>
                    <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-[#fb0000]">
                      PORTAL 02 · SUPERVISOR WORKSPACE
                    </p>
                    <h2
                      className="text-[22px] font-black uppercase leading-none tracking-[-0.025em] text-[#0a0a0a]"
                      style={{ fontFamily: "'Archivo', sans-serif", fontStretch: "70%" }}
                    >
                      Supervisor Portal
                    </h2>
                  </div>
                </div>
                <span className="inline-flex items-center gap-1 rounded bg-[#fb0000] px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                  <svg viewBox="0 0 32 32" aria-hidden="true" className="size-2.5">
                    <polygon points={UPROAR_SPIN_BURST} fill="currentColor" />
                  </svg>
                  SUPERVISOR
                </span>
              </div>

              <p className="mt-3 text-[13px] leading-relaxed text-[#52525b]">
                Sign in with the User ID &amp; password provisioned by your Admin to submit Inputs, set Goals, and generate outputs.
              </p>

              <form onSubmit={(e) => void submitSupervisor(e)} className="mt-4 space-y-3">
                <div>
                  <label className="label" htmlFor="sup-user-id">
                    Supervisor User ID
                  </label>
                  <input
                    id="sup-user-id"
                    type="text"
                    className="field"
                    value={supUserId}
                    onChange={(e) => setSupUserId(e.target.value)}
                    placeholder="e.g. priya_sup"
                    autoComplete="username"
                    required
                  />
                </div>
                <div>
                  <label className="label" htmlFor="sup-password">
                    Password
                  </label>
                  <input
                    id="sup-password"
                    type="password"
                    className="field"
                    value={supPassword}
                    onChange={(e) => setSupPassword(e.target.value)}
                    placeholder="Enter supervisor password"
                    autoComplete="current-password"
                    required
                  />
                </div>

                {supError ? (
                  <p className="rounded-lg border border-[#fecaca] bg-[#fff1f2] px-3 py-2 text-xs font-medium text-[#b91c1c]">
                    {supError}
                  </p>
                ) : null}

                <button
                  type="submit"
                  disabled={supBusy || status === "offline"}
                  className="btn mt-2 w-full border border-[#fb0000] bg-[#fb0000] !py-2.5 font-semibold text-white transition-colors hover:border-[#0a0a0a] hover:bg-[#0a0a0a] disabled:opacity-60"
                >
                  {supBusy ? "Signing in…" : "Sign in to Supervisor Portal"}
                  <ArrowRightIcon size={15} />
                </button>
              </form>
            </div>

            <div className="mt-5 rounded-xl border border-[#fecaca] bg-[#fff5f5] px-3 py-2 text-[11px] text-[#991b1b]">
              Security-flagged outputs require Admin approval inside the Admin Supervisor Hub before PDF/output export.
            </div>
          </section>

          {/* Card 3: Author Login Card */}
          <section className="relative flex flex-col justify-between overflow-hidden rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white p-6 shadow-[4px_4px_0_#0a0a0a]">
            <div>
              <div className="flex items-center justify-between gap-2 border-b border-[#e4e4e7] pb-4">
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#0a0a0a] text-white">
                    <UsersIcon size={17} />
                  </span>
                  <div>
                    <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-[#52525b]">
                      PORTAL 03 · AUTHOR WORKSPACE
                    </p>
                    <h2
                      className="text-[22px] font-black uppercase leading-none tracking-[-0.025em] text-[#0a0a0a]"
                      style={{ fontFamily: "'Archivo', sans-serif", fontStretch: "70%" }}
                    >
                      Author Portal
                    </h2>
                  </div>
                </div>
                <span className="rounded bg-[#27272a] px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                  AUTHOR
                </span>
              </div>

              <p className="mt-3 text-[13px] leading-relaxed text-[#52525b]">
                Create projects, upload sources, generate deliverables, and submit outputs for review. Approval and audit routes stay locked (HTTP 403).
              </p>

              <form onSubmit={(e) => void submitAuthor(e)} className="mt-4 space-y-3">
                <div>
                  <label className="label" htmlFor="author-user-id">
                    Author User ID
                  </label>
                  <input
                    id="author-user-id"
                    type="text"
                    className="field"
                    value={authorUserId}
                    onChange={(e) => setAuthorUserId(e.target.value)}
                    placeholder="author"
                    autoComplete="username"
                    required
                  />
                </div>
                <div>
                  <label className="label" htmlFor="author-password">
                    Password
                  </label>
                  <input
                    id="author-password"
                    type="password"
                    className="field"
                    value={authorPassword}
                    onChange={(e) => setAuthorPassword(e.target.value)}
                    placeholder="Enter author password"
                    autoComplete="current-password"
                    required
                  />
                </div>

                {authorError ? (
                  <p className="rounded-lg border border-[#fecaca] bg-[#fff1f2] px-3 py-2 text-xs font-medium text-[#b91c1c]">
                    {authorError}
                  </p>
                ) : null}

                <button
                  type="submit"
                  disabled={authorBusy || status === "offline"}
                  className="btn-primary mt-2 w-full !py-2.5"
                >
                  {authorBusy ? "Signing in…" : "Sign in to Author Portal"}
                  <ArrowRightIcon size={15} />
                </button>
              </form>
            </div>

            <div className="mt-5 flex items-center justify-between gap-2 rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-3 py-2 text-[11px] text-[#52525b]">
              <span>
                Local demo account: <code className="font-mono font-semibold text-[#0a0a0a]">author</code> /{" "}
                <code className="font-mono font-semibold text-[#0a0a0a]">author123</code>
              </span>
              <button
                type="button"
                onClick={() => {
                  setAuthorUserId("author");
                  setAuthorPassword("author123");
                }}
                className="font-mono text-[10.5px] font-semibold uppercase tracking-wider text-[#fb0000] hover:underline"
              >
                Fill
              </button>
            </div>
          </section>

          {/* Card 4: Reviewer Login Card */}
          <section className="relative flex flex-col justify-between overflow-hidden rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white p-6 shadow-[4px_4px_0_#0a0a0a]">
            <div>
              <div className="flex items-center justify-between gap-2 border-b border-[#e4e4e7] pb-4">
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#0a0a0a] text-[#fb0000]">
                    <ShieldIcon size={17} />
                  </span>
                  <div>
                    <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-[#52525b]">
                      PORTAL 04 · REVIEW &amp; VERIFY
                    </p>
                    <h2
                      className="text-[22px] font-black uppercase leading-none tracking-[-0.025em] text-[#0a0a0a]"
                      style={{ fontFamily: "'Archivo', sans-serif", fontStretch: "70%" }}
                    >
                      Reviewer Portal
                    </h2>
                  </div>
                </div>
                <span className="rounded bg-[#b91c1c] px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                  REVIEWER
                </span>
              </div>

              <p className="mt-3 text-[13px] leading-relaxed text-[#52525b]">
                Inspect evidence &amp; verification claims, mark false flags with audit notes, and approve or reject releases. Admin settings stay locked.
              </p>

              <form onSubmit={(e) => void submitReviewer(e)} className="mt-4 space-y-3">
                <div>
                  <label className="label" htmlFor="reviewer-user-id">
                    Reviewer User ID
                  </label>
                  <input
                    id="reviewer-user-id"
                    type="text"
                    className="field"
                    value={reviewerUserId}
                    onChange={(e) => setReviewerUserId(e.target.value)}
                    placeholder="reviewer"
                    autoComplete="username"
                    required
                  />
                </div>
                <div>
                  <label className="label" htmlFor="reviewer-password">
                    Password
                  </label>
                  <input
                    id="reviewer-password"
                    type="password"
                    className="field"
                    value={reviewerPassword}
                    onChange={(e) => setReviewerPassword(e.target.value)}
                    placeholder="Enter reviewer password"
                    autoComplete="current-password"
                    required
                  />
                </div>

                {reviewerError ? (
                  <p className="rounded-lg border border-[#fecaca] bg-[#fff1f2] px-3 py-2 text-xs font-medium text-[#b91c1c]">
                    {reviewerError}
                  </p>
                ) : null}

                <button
                  type="submit"
                  disabled={reviewerBusy || status === "offline"}
                  className="btn-primary mt-2 w-full !py-2.5"
                >
                  {reviewerBusy ? "Signing in…" : "Sign in to Reviewer Portal"}
                  <ArrowRightIcon size={15} />
                </button>
              </form>
            </div>

            <div className="mt-5 flex items-center justify-between gap-2 rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-3 py-2 text-[11px] text-[#52525b]">
              <span>
                Local demo account: <code className="font-mono font-semibold text-[#0a0a0a]">reviewer</code> /{" "}
                <code className="font-mono font-semibold text-[#0a0a0a]">reviewer123</code>
              </span>
              <button
                type="button"
                onClick={() => {
                  setReviewerUserId("reviewer");
                  setReviewerPassword("reviewer123");
                }}
                className="font-mono text-[10.5px] font-semibold uppercase tracking-wider text-[#fb0000] hover:underline"
              >
                Fill
              </button>
            </div>
          </section>
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#71717a]">
          <span>Local-first. Private by design. Role permissions enforced on the API.</span>
          <div className="flex gap-4">
            <Link href="/about" className="link text-xs">
              About DYNAMISM
            </Link>
            <Link href="/help" className="link text-xs">
              Help
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
