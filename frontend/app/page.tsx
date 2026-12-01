"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  ClipboardList,
  FilePlus2,
  Leaf,
  LogOut,
  MapPin,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

const configuredApi = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const API = /^https?:\/\//.test(configuredApi) ? configuredApi : `https://${configuredApi}`;
const IssueMap = dynamic(() => import("./IssueMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[380px] items-center justify-center rounded-2xl bg-slate-100 text-sm text-slate-500">
      Loading map...
    </div>
  ),
});
const statuses = [
  "SUBMITTED",
  "UNDER_REVIEW",
  "ASSIGNED",
  "IN_PROGRESS",
  "RESOLVED",
  "REJECTED",
  "REOPENED",
];
const categories = [
  "ROAD_DAMAGE",
  "GARBAGE",
  "WATER_LEAKAGE",
  "STREETLIGHT",
  "DRAINAGE",
  "OTHER",
];
const nice = (value: string) =>
  value.replaceAll("_", " ").toLowerCase().replace(/\b\w/g, (letter) => letter.toUpperCase());

type User = { id: number; name: string; email: string; role: "CITIZEN" | "ADMIN" | "STAFF" };
type SignInRole = User["role"];
type ImageInfo = { id: number; name: string; url: string };
type Complaint = {
  id: number;
  complaint_number: string;
  title: string;
  description: string;
  category: string;
  ai_category: string;
  ai_confidence: number;
  priority: string;
  status: string;
  address: string;
  latitude: number | null;
  longitude: number | null;
  images: ImageInfo[];
  citizen_name: string;
  staff_name: string | null;
  created_at: string;
};
type FormValues = {
  title: string;
  description: string;
  category: string;
  address: string;
  latitude: string;
  longitude: string;
};
type AuditEntry = {
  id: number;
  actor_id: number | null;
  action: string;
  entity_type: string;
  entity_id: number | null;
  details: Record<string, unknown>;
  created_at: string;
};

const emptyForm: FormValues = {
  title: "",
  description: "",
  category: "ROAD_DAMAGE",
  address: "",
  latitude: "",
  longitude: "",
};

export default function Home() {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState("");
  const [view, setView] = useState("home");
  const [rows, setRows] = useState<Complaint[]>([]);
  const [stats, setStats] = useState<Record<string, any> | null>(null);
  const [staff, setStaff] = useState<User[]>([]);
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [signInRole, setSignInRole] = useState<SignInRole>("CITIZEN");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("ALL");
  const [files, setFiles] = useState<File[]>([]);
  const [socketConnected, setSocketConnected] = useState(false);
  const [auth, setAuth] = useState({ name: "", email: "", password: "", phone: "" });
  const [form, setForm] = useState<FormValues>(emptyForm);

  const api = useCallback(
    async (path: string, method = "GET", body?: unknown) => {
      const isForm = typeof FormData !== "undefined" && body instanceof FormData;
      const response = await fetch(`${API}${path}`, {
        method,
        headers: {
          ...(isForm ? {} : { "Content-Type": "application/json" }),
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        ...(body
          ? { body: isForm ? body : JSON.stringify(body) }
          : {}),
      });
      const result = await response.json().catch(() => ({ detail: "Server response error" }));
      if (!response.ok) {
        const detail = Array.isArray(result.detail)
          ? result.detail
              .map(
                (issue: { loc?: string[]; msg?: string }) =>
                  `${issue.loc?.slice(1).join(" ") ? `${issue.loc.slice(1).join(" ")}: ` : ""}${issue.msg || "Invalid value"}`,
              )
              .join("; ")
          : result.detail;
        throw new Error(typeof detail === "string" ? detail : "Request failed");
      }
      return result;
    },
    [token],
  );

  const refresh = useCallback(async () => {
    if (!token || !user) return;
    const [complaints, summary] = await Promise.all([
      api("/complaints"),
      api("/dashboard/summary"),
    ]);
    setRows(complaints);
    setStats(summary);
    if (user.role === "ADMIN") {
      const [members, events] = await Promise.all([api("/staff"), api("/admin/audit")]);
      setStaff(members);
      setAudit(events);
    }
  }, [api, token, user]);

  useEffect(() => {
    const savedToken = localStorage.getItem("cf_token");
    const savedUser = localStorage.getItem("cf_user");
    if (savedToken && savedUser) {
      try {
        setToken(savedToken);
        setUser(JSON.parse(savedUser));
        setView("dashboard");
      } catch {
        localStorage.removeItem("cf_token");
        localStorage.removeItem("cf_user");
      }
    }
  }, []);

  useEffect(() => {
    if (token && user) refresh().catch((cause) => setError(cause.message));
  }, [refresh, token, user]);

  useEffect(() => {
    if (!token || !user) return;
    let closed = false;
    let retry: ReturnType<typeof setTimeout>;
    let socket: WebSocket;
    const connect = () => {
      const endpoint = new URL(API || window.location.origin);
      endpoint.protocol = endpoint.protocol === "https:" ? "wss:" : "ws:";
      endpoint.pathname = "/ws/complaints";
      endpoint.search = "";
      socket = new WebSocket(endpoint.toString(), ["civicfix", token]);
      socket.onopen = () => setSocketConnected(true);
      socket.onmessage = () => refresh().catch((cause) => setError(cause.message));
      socket.onclose = () => {
        setSocketConnected(false);
        if (!closed) retry = setTimeout(connect, 2500);
      };
      socket.onerror = () => socket.close();
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(retry);
      socket?.close();
    };
  }, [refresh, token, user]);

  async function submitAuth(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const payload =
        mode === "register"
          ? { ...auth, phone: auth.phone.trim() || null }
          : { email: auth.email, password: auth.password };
      const result = await api(
        mode === "login" ? "/auth/login" : "/auth/register",
        "POST",
        payload,
      );
      if (mode === "login" && result.user.role !== signInRole) {
        const roleNames: Record<SignInRole, string> = {
          CITIZEN: "citizen",
          STAFF: "staff",
          ADMIN: "admin",
        };
        throw new Error(
          `This account is not registered as ${roleNames[signInRole]}. Select the correct sign-in type.`,
        );
      }
      setToken(result.access_token);
      setUser(result.user);
      localStorage.setItem("cf_token", result.access_token);
      localStorage.setItem("cf_user", JSON.stringify(result.user));
      setView("dashboard");
      setMessage("Welcome to CivicFix.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  function logout() {
    localStorage.removeItem("cf_token");
    localStorage.removeItem("cf_user");
    setToken("");
    setUser(null);
    setRows([]);
    setStats(null);
    setView("home");
    setSocketConnected(false);
  }

  async function submitReport(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const matches = await api("/complaints/duplicates", "POST", {
        title: form.title,
        description: form.description,
        category: form.category,
      });
      if (
        matches.length &&
        !window.confirm(
          `This report may be similar to ${matches
            .map(
              (match: { complaint_number: string; similarity: number }) =>
                `${match.complaint_number} (${Math.round(match.similarity * 100)}%)`,
            )
            .join(", ")}. Submit it anyway?`,
        )
      ) {
        return;
      }

      const created: Complaint = await api("/complaints", "POST", {
        ...form,
        latitude: form.latitude ? Number(form.latitude) : null,
        longitude: form.longitude ? Number(form.longitude) : null,
      });
      try {
        for (const image of files) {
          const upload = new FormData();
          upload.append("file", image);
          await api(`/complaints/${created.id}/images`, "POST", upload);
        }
      } catch (cause) {
        setForm(emptyForm);
        setFiles([]);
        setView("complaints");
        await refresh();
        throw new Error(
          `Report was submitted, but an image upload failed: ${cause instanceof Error ? cause.message : "Upload failed"}`,
        );
      }

      setForm(emptyForm);
      setFiles([]);
      setMessage("Report submitted successfully.");
      setView("complaints");
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Report submission failed");
    } finally {
      setBusy(false);
    }
  }

  async function updateStatus(complaint: Complaint, status: string) {
    try {
      await api(`/complaints/${complaint.id}/status`, "PATCH", {
        status,
        note: "Updated by staff/admin",
      });
      await refresh();
      setMessage("Complaint status updated.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Status update failed");
    }
  }

  async function assignStaff(complaint: Complaint, staffId: string) {
    try {
      await api(`/complaints/${complaint.id}/assign`, "PATCH", {
        staff_id: Number(staffId),
      });
      await refresh();
      setMessage("Staff assigned.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Staff assignment failed");
    }
  }

  function chooseImages(event: React.ChangeEvent<HTMLInputElement>) {
    const selected = Array.from(event.target.files || []);
    if (selected.length > 5) {
      setError("Choose up to 5 images for a report.");
      event.target.value = "";
      return;
    }
    const invalid = selected.find(
      (file) =>
        file.size > 5 * 1024 * 1024 ||
        !["image/png", "image/jpeg", "image/webp"].includes(file.type),
    );
    if (invalid) {
      setError("Images must be PNG, JPEG, or WebP and 5 MB or smaller.");
      event.target.value = "";
      return;
    }
    setError("");
    setFiles(selected);
  }

  const visible = useMemo(
    () =>
      rows.filter(
        (complaint) =>
          (filter === "ALL" || complaint.status === filter) &&
          `${complaint.title} ${complaint.complaint_number} ${complaint.address}`
            .toLowerCase()
            .includes(search.toLowerCase()),
      ),
    [filter, rows, search],
  );

  return (
    <main className="min-h-screen">
      <header className="sticky top-0 z-20 border-b bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4">
          <button
            onClick={() => setView(user ? "dashboard" : "home")}
            className="flex items-center gap-3"
          >
            <span className="rounded-xl bg-emerald-700 p-2.5 text-white">
              <Leaf />
            </span>
            <span className="text-xl font-black">
              Civic<span className="text-emerald-700">Fix</span>
              <small className="block text-[9px] font-bold uppercase tracking-[.2em] text-slate-400">
                Better neighborhoods
              </small>
            </span>
          </button>
          {user ? (
            <div className="flex items-center gap-3">
              <span className="hidden text-right sm:block">
                <b className="block text-sm">{user.name}</b>
                <small className="font-bold text-emerald-700">{nice(user.role)}</small>
              </span>
              <span
                title={socketConnected ? "Live updates connected" : "Connecting to live updates"}
                className={`h-2.5 w-2.5 rounded-full ${socketConnected ? "bg-emerald-500" : "bg-amber-400"}`}
              />
              <button onClick={logout} className="rounded-xl border p-2.5" aria-label="Sign out">
                <LogOut size={17} />
              </button>
            </div>
          ) : (
            <button
              onClick={() => setView("auth")}
              className="rounded-xl bg-emerald-700 px-5 py-3 text-sm font-bold text-white"
            >
              Sign in <ArrowRight className="ml-1 inline" size={15} />
            </button>
          )}
        </div>
      </header>

      {!user && view !== "auth" && (
        <>
          <section className="relative overflow-hidden bg-[#eaf4ee]">
            <div className="mx-auto grid max-w-7xl items-center gap-10 px-5 py-20 md:grid-cols-2 md:py-28">
              <div>
                <span className="rounded-full bg-white px-3 py-2 text-xs font-bold text-emerald-800">
                  ✦ COMMUNITY-POWERED CIVIC ACTION
                </span>
                <h1 className="mt-7 text-5xl font-black leading-[1.08] tracking-tight md:text-6xl">
                  Small reports.
                  <br />
                  <span className="text-emerald-700">Big improvements.</span>
                </h1>
                <p className="mt-6 max-w-xl text-lg leading-8 text-slate-600">
                  Make your neighborhood better. Report public issues, follow every update, and help
                  local teams take action where it matters.
                </p>
                <div className="mt-8 flex flex-wrap gap-3">
                  <button
                    onClick={() => {
                      setView("auth");
                      setMode("register");
                    }}
                    className="rounded-xl bg-emerald-700 px-6 py-4 font-bold text-white"
                  >
                    Report an issue <ArrowRight className="ml-2 inline" size={17} />
                  </button>
                  <button
                    onClick={() => {
                      setView("auth");
                      setMode("login");
                    }}
                    className="rounded-xl border bg-white px-6 py-4 font-bold"
                  >
                    Track a report
                  </button>
                </div>
                <p className="mt-8 text-xs font-semibold text-slate-500">
                  <ShieldCheck className="mr-1 inline text-emerald-700" /> Transparent updates
                  <MapPin className="ml-4 mr-1 inline text-emerald-700" /> Location-aware
                </p>
              </div>
              <div className="rounded-[2rem] border-8 border-white bg-white p-5 shadow-2xl">
                <div className="flex justify-between">
                  <div>
                    <small className="font-bold tracking-widest text-emerald-700">CIVIC PULSE</small>
                    <h2 className="mt-1 text-xl font-black">Your community, in focus</h2>
                  </div>
                  <span className="h-fit rounded-full bg-emerald-50 px-3 py-1 text-xs text-emerald-700">
                    Preview
                  </span>
                </div>
                <div
                  className="relative mt-5 h-56 overflow-hidden rounded-2xl bg-[#dcebe1]"
                  style={{
                    backgroundImage:
                      "linear-gradient(35deg,transparent 47%,white 48%,white 51%,transparent 52%),linear-gradient(120deg,transparent 42%,white 43%,white 46%,transparent 47%)",
                    backgroundSize: "150px 110px",
                  }}
                >
                  {[
                    [20, 25],
                    [65, 20],
                    [48, 68],
                    [78, 70],
                  ].map(([x, y], index) => (
                    <span
                      key={index}
                      className="absolute rounded-full border-2 border-white bg-emerald-700 p-2 text-white shadow"
                      style={{ left: `${x}%`, top: `${y}%` }}
                    >
                      <MapPin size={15} />
                    </span>
                  ))}
                  <span className="absolute bottom-3 left-3 rounded-lg bg-white px-3 py-2 text-xs">
                    Interactive issue maps
                  </span>
                </div>
                <div className="mt-4 grid grid-cols-3 gap-3">
                  {["01 · Report", "02 · Track", "03 · Resolve"].map((item) => (
                    <div key={item} className="rounded-xl bg-slate-50 p-3 text-center text-xs font-bold">
                      {item}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </section>
          <section className="mx-auto max-w-7xl px-5 py-16">
            <div className="text-center">
              <small className="font-bold tracking-widest text-emerald-700">
                A CLEARER WAY FORWARD
              </small>
              <h2 className="mt-3 text-3xl font-black">
                From a reported issue to a real solution
              </h2>
            </div>
            <div className="mt-9 grid gap-4 md:grid-cols-3">
              {[
                ["01", "Speak up", "Share what needs attention with a clear description and location."],
                ["02", "Stay informed", "Follow your complaint through review and assignment."],
                ["03", "See the change", "Field teams update progress so residents can follow along."],
              ].map(([number, title, description]) => (
                <article key={number} className="rounded-2xl border bg-white p-6">
                  <b className="text-emerald-700">{number}</b>
                  <h3 className="mt-4 text-xl font-extrabold">{title}</h3>
                  <p className="mt-2 leading-7 text-slate-500">{description}</p>
                </article>
              ))}
            </div>
          </section>
        </>
      )}

      {view === "auth" && !user && (
        <section className="mx-auto grid min-h-[75vh] max-w-5xl items-center gap-10 px-5 py-12 md:grid-cols-2">
          <div>
            <small className="font-bold tracking-widest text-emerald-700">WELCOME TO CIVICFIX</small>
            <h1 className="mt-4 text-4xl font-black">
              Your voice can <span className="text-emerald-700">move things forward.</span>
            </h1>
            <p className="mt-4 leading-7 text-slate-500">
              Sign in to report a civic issue, track progress, or manage community requests.
            </p>
          </div>
          <form onSubmit={submitAuth} className="rounded-3xl border bg-white p-7 shadow-xl">
            {mode === "login" && (
              <fieldset>
                <legend className="mb-2 text-sm font-bold">Sign in as</legend>
                <div className="grid grid-cols-3 gap-2 rounded-xl bg-slate-100 p-1">
                  {(
                    [
                      ["CITIZEN", "Citizen"],
                      ["STAFF", "Staff"],
                      ["ADMIN", "Admin"],
                    ] as const
                  ).map(([role, label]) => (
                    <button
                      key={role}
                      type="button"
                      aria-pressed={signInRole === role}
                      onClick={() => {
                        setSignInRole(role);
                        setError("");
                      }}
                      className={`rounded-lg px-2 py-2.5 text-sm font-bold ${
                        signInRole === role
                          ? "bg-white text-emerald-700 shadow"
                          : "text-slate-600"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </fieldset>
            )}
            <div className="flex rounded-xl bg-slate-100 p-1">
              <button
                type="button"
                onClick={() => setMode("login")}
                className={`flex-1 rounded-lg p-2 font-bold ${mode === "login" ? "bg-white text-emerald-700 shadow" : ""}`}
              >
                Sign in
              </button>
              <button
                type="button"
                onClick={() => setMode("register")}
                className={`flex-1 rounded-lg p-2 font-bold ${mode === "register" ? "bg-white text-emerald-700 shadow" : ""}`}
              >
                Create account
              </button>
            </div>
            <h2 className="mt-6 text-2xl font-black">
              {mode === "login"
                ? `Welcome back, ${nice(signInRole)}`
                : "Join your community"}
            </h2>
            {mode === "register" && (
              <>
                <Input
                  label="Full name"
                  value={auth.name}
                  change={(name) => setAuth({ ...auth, name })}
                />
                <Input
                  label="Phone number in international format, e.g. +15551234567 (optional for SMS)"
                  value={auth.phone}
                  change={(phone) => setAuth({ ...auth, phone })}
                  type="tel"
                  optional
                />
              </>
            )}
            <Input
              label="Email address"
              value={auth.email}
              change={(email) => setAuth({ ...auth, email })}
              type="email"
            />
            <Input
              label="Password"
              value={auth.password}
              change={(password) => setAuth({ ...auth, password })}
              type="password"
            />
            <Notice error={error} success={message} />
            <button
              disabled={busy}
              className="mt-5 w-full rounded-xl bg-emerald-700 py-3.5 font-bold text-white disabled:opacity-60"
            >
              {busy ? "Please wait..." : mode === "login" ? "Sign in" : "Create account"}
            </button>
          </form>
        </section>
      )}

      {user && (
        <section className="mx-auto max-w-7xl px-5 py-9">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <small className="font-bold tracking-widest text-emerald-700">
                {nice(user.role)} WORKSPACE
              </small>
              <h1 className="mt-2 text-3xl font-black">
                Hello, {user.role === "STAFF" ? "Staff" : user.name.split(" ")[0]}.
              </h1>
              <p className="mt-1 text-slate-500">
                Here’s what’s happening with your community reports.
              </p>
            </div>
            {user.role === "CITIZEN" && (
              <button
                onClick={() => setView("report")}
                className="rounded-xl bg-emerald-700 px-5 py-3 font-bold text-white"
              >
                <FilePlus2 className="mr-2 inline" size={16} /> New report
              </button>
            )}
          </div>
          <nav className="my-7 flex flex-wrap gap-2 border-b pb-4">
            {[
              "dashboard",
              "complaints",
              ...(user.role === "CITIZEN" ? ["report"] : []),
              "map",
              ...(user.role === "ADMIN" ? ["audit"] : []),
            ].map((item) => (
              <button
                key={item}
                onClick={() => setView(item)}
                className={`rounded-xl px-4 py-2.5 text-sm font-bold ${
                  view === item ? "bg-emerald-700 text-white" : "bg-white text-slate-600"
                }`}
              >
                {item === "dashboard"
                  ? "Overview"
                  : item === "complaints"
                    ? user.role === "STAFF"
                      ? "My tasks"
                      : "Complaints"
                    : item === "report"
                      ? "Report an issue"
                      : item === "audit"
                        ? "Activity log"
                        : "Map"}
              </button>
            ))}
          </nav>
          <Notice error={error} success={message} />

          {view === "dashboard" && (
            <>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {[
                  ["Total reports", stats?.total ?? 0, ClipboardList],
                  ["Open issues", stats?.open ?? 0, Activity],
                  ["Resolved", stats?.resolved ?? 0, CheckCircle2],
                  ["Resolution rate", `${stats?.resolution_rate ?? 0}%`, Activity],
                ].map(([label, value, Icon]: any) => (
                  <div key={label} className="rounded-2xl border bg-white p-5">
                    <div className="flex justify-between text-sm font-semibold text-slate-500">
                      {label}
                      <Icon size={18} className="text-emerald-700" />
                    </div>
                    <p className="mt-4 text-3xl font-black">{value}</p>
                  </div>
                ))}
              </div>
              <div className="mt-6 grid gap-5 lg:grid-cols-[1.3fr_.7fr]">
                <div className="rounded-2xl border bg-white p-6">
                  <h2 className="text-lg font-extrabold">Recent reports</h2>
                  <div className="mt-4 space-y-3">
                    {rows.slice(0, 5).map((complaint) => (
                      <ComplaintRow key={complaint.id} complaint={complaint} />
                    ))}
                    {!rows.length && (
                      <p className="py-8 text-center text-sm text-slate-400">No reports yet.</p>
                    )}
                  </div>
                </div>
                <div className="rounded-2xl bg-[#143d30] p-6 text-white">
                  <Sparkles />
                  <h2 className="mt-4 text-xl font-black">Smarter issue handling</h2>
                  <p className="mt-3 text-sm leading-7 text-emerald-100/80">
                    Category and priority suggestions help teams review reports. Similar reports are
                    flagged before submission.
                  </p>
                  <p className="mt-7 text-xs font-bold uppercase tracking-widest text-emerald-200">
                    Resolution rate
                  </p>
                  <b className="mt-2 block text-4xl">{stats?.resolution_rate ?? 0}%</b>
                </div>
              </div>
            </>
          )}

          {view === "report" && user.role === "CITIZEN" && (
            <form
              onSubmit={submitReport}
              className="mx-auto max-w-3xl space-y-4 rounded-2xl border bg-white p-7"
            >
              <small className="font-bold tracking-widest text-emerald-700">NEW CIVIC REPORT</small>
              <h2 className="text-2xl font-black">What needs attention?</h2>
              <Input
                label="Issue title"
                value={form.title}
                change={(title) => setForm({ ...form, title })}
                minLength={5}
              />
              <label className="block text-sm font-bold">
                Category
                <select
                  value={form.category}
                  onChange={(event) => setForm({ ...form, category: event.target.value })}
                  className="mt-2 w-full rounded-xl border p-3"
                >
                  {categories.map((category) => (
                    <option key={category}>{category}</option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-bold">
                Description
                <textarea
                  required
                  minLength={10}
                  rows={4}
                  value={form.description}
                  onChange={(event) => setForm({ ...form, description: event.target.value })}
                  className="mt-2 w-full rounded-xl border p-3"
                  placeholder="Describe the issue and its impact..."
                />
              </label>
              <Input
                label="Address / location"
                value={form.address}
                change={(address) => setForm({ ...form, address })}
                minLength={4}
              />
              <p className="text-sm font-bold">Select a location on the map (optional)</p>
              <IssueMap
                issues={[]}
                selected={
                  form.latitude && form.longitude
                    ? [Number(form.latitude), Number(form.longitude)]
                    : null
                }
                onSelect={(latitude, longitude) =>
                  setForm({
                    ...form,
                    latitude: latitude.toFixed(6),
                    longitude: longitude.toFixed(6),
                  })
                }
              />
              <div className="grid gap-4 sm:grid-cols-2">
                <Input
                  label="Latitude (optional)"
                  value={form.latitude}
                  change={(latitude) => setForm({ ...form, latitude })}
                  optional
                />
                <Input
                  label="Longitude (optional)"
                  value={form.longitude}
                  change={(longitude) => setForm({ ...form, longitude })}
                  optional
                />
              </div>
              <label className="block text-sm font-bold">
                Add images (up to 5, max 5 MB each)
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  multiple
                  onChange={chooseImages}
                  className="mt-2 block w-full rounded-xl border p-3 font-normal"
                />
              </label>
              {!!files.length && (
                <p className="text-xs text-slate-500">
                  Selected: {files.map((file) => file.name).join(", ")}
                </p>
              )}
              <p className="rounded-xl bg-emerald-50 p-3 text-xs text-emerald-900">
                <Sparkles className="mr-1 inline" size={14} /> We’ll flag likely duplicates before
                submitting. Category and priority suggestions are reviewed by staff.
              </p>
              <Notice error={error} success={message} />
              <button
                disabled={busy}
                className="w-full rounded-xl bg-emerald-700 py-3 font-bold text-white disabled:opacity-60"
              >
                {busy ? "Submitting..." : "Submit report"}
              </button>
            </form>
          )}

          {view === "complaints" && (
            <div className="rounded-2xl border bg-white p-5">
              <div className="flex flex-wrap justify-between gap-3">
                <div>
                  <h2 className="text-lg font-extrabold">
                    {user.role === "STAFF" ? "Assigned tasks" : "Complaint register"}
                  </h2>
                  <small className="text-slate-400">{visible.length} reports</small>
                </div>
                <div className="flex gap-2">
                  <div className="relative">
                    <Search className="absolute left-3 top-3 text-slate-400" size={16} />
                    <input
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                      placeholder="Search..."
                      className="w-40 rounded-xl border py-2 pl-9 pr-2 text-sm"
                    />
                  </div>
                  <select
                    value={filter}
                    onChange={(event) => setFilter(event.target.value)}
                    className="rounded-xl border px-2 text-sm"
                  >
                    <option value="ALL">All statuses</option>
                    {statuses.map((status) => (
                      <option key={status}>{status}</option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="mt-5 space-y-3">
                {visible.map((complaint) => (
                  <article key={complaint.id} className="rounded-xl border p-4">
                    <div className="flex flex-wrap justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <small className="font-black text-emerald-700">
                          {complaint.complaint_number}
                        </small>
                        <span className="ml-2 rounded-full bg-amber-50 px-2 py-1 text-[10px] font-bold">
                          {nice(complaint.status)}
                        </span>
                        <span className="ml-2 rounded-full bg-slate-100 px-2 py-1 text-[10px] font-bold">
                          {complaint.priority}
                        </span>
                        <h3 className="mt-2 font-extrabold">{complaint.title}</h3>
                        <p className="mt-1 text-sm text-slate-500">{complaint.description}</p>
                        <p className="mt-2 text-xs text-slate-400">
                          <MapPin className="mr-1 inline" size={13} />
                          {complaint.address} · {nice(complaint.category)}
                        </p>
                        <p className="mt-1 text-xs text-slate-400">
                          AI suggestion: {nice(complaint.ai_category)} (
                          {Math.round(complaint.ai_confidence * 100)}%)
                          {user.role === "ADMIN" &&
                            ` · Citizen: ${complaint.citizen_name} · Staff: ${complaint.staff_name || "Unassigned"}`}
                        </p>
                        {!!complaint.images.length && (
                          <ComplaintImages images={complaint.images} token={token} />
                        )}
                      </div>
                      <div className="flex flex-col gap-2">
                        {user.role === "ADMIN" && (
                          <select
                            defaultValue=""
                            onChange={(event) =>
                              event.target.value && assignStaff(complaint, event.target.value)
                            }
                            className="max-w-40 rounded-lg border p-2 text-xs"
                          >
                            <option value="" disabled>
                              Assign staff
                            </option>
                            {staff.map((member) => (
                              <option key={member.id} value={member.id}>
                                {member.name}
                              </option>
                            ))}
                          </select>
                        )}
                        {user.role !== "CITIZEN" && (
                          <select
                            value={complaint.status}
                            onChange={(event) => updateStatus(complaint, event.target.value)}
                            className="max-w-40 rounded-lg border p-2 text-xs"
                          >
                            {statuses.map((status) => (
                              <option key={status}>{status}</option>
                            ))}
                          </select>
                        )}
                      </div>
                    </div>
                  </article>
                ))}
                {!visible.length && (
                  <p className="py-10 text-center text-sm text-slate-400">
                    No matching complaints found.
                  </p>
                )}
              </div>
            </div>
          )}

          {view === "map" && (
            <div className="space-y-4 rounded-2xl border bg-white p-5">
              <div>
                <h2 className="text-xl font-extrabold">Report locations</h2>
                <p className="mt-1 text-sm text-slate-500">
                  Map pins show reports that include coordinates. Click a pin for its status.
                </p>
              </div>
              <IssueMap issues={rows} />
            </div>
          )}

          {view === "audit" && user.role === "ADMIN" && (
            <div className="rounded-2xl border bg-white p-5">
              <h2 className="text-xl font-extrabold">Recent activity</h2>
              <p className="mt-1 text-sm text-slate-500">Administrative audit history.</p>
              <div className="mt-4 space-y-2">
                {audit.map((entry) => (
                  <article key={entry.id} className="rounded-xl bg-slate-50 p-4">
                    <div className="flex flex-wrap justify-between gap-2">
                      <b className="text-sm">{nice(entry.action)}</b>
                      <time className="text-xs text-slate-500">
                        {new Date(entry.created_at).toLocaleString()}
                      </time>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {entry.entity_type} #{entry.entity_id ?? "—"} · actor{" "}
                      {entry.actor_id ?? "system"}
                    </p>
                    {!!Object.keys(entry.details).length && (
                      <pre className="mt-2 overflow-auto text-xs text-slate-500">
                        {JSON.stringify(entry.details)}
                      </pre>
                    )}
                  </article>
                ))}
                {!audit.length && (
                  <p className="py-8 text-center text-sm text-slate-400">No activity recorded yet.</p>
                )}
              </div>
            </div>
          )}
        </section>
      )}

      <footer className="mt-16 border-t bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap justify-between gap-3 px-5 py-8 text-xs text-slate-400">
          <b className="text-base text-slate-800">
            Civic<span className="text-emerald-700">Fix</span>
          </b>
          <span>Community-first civic issue management · MVP build</span>
          <span>Better neighborhoods start here.</span>
        </div>
      </footer>
    </main>
  );
}

function Input({
  label,
  value,
  change,
  type = "text",
  optional = false,
  minLength,
}: {
  label: string;
  value: string;
  change: (value: string) => void;
  type?: string;
  optional?: boolean;
  minLength?: number;
}) {
  return (
    <label className="block text-sm font-bold">
      {label}
      <input
        required={!optional}
        value={value}
        type={type}
        pattern={type === "tel" ? "\\+[1-9][0-9]{6,14}" : undefined}
        autoComplete={type === "email" ? "email" : undefined}
        minLength={minLength ?? (type === "password" ? 8 : undefined)}
        onChange={(event) => change(event.target.value)}
        className="mt-2 w-full rounded-xl border p-3 font-normal outline-none focus:border-emerald-600"
      />
      {type === "password" && (
        <span className="mt-1 block text-xs font-normal text-slate-500">
          Use at least 8 characters.
        </span>
      )}
    </label>
  );
}

function Notice({ error, success }: { error: string; success: string }) {
  return (
    <>
      {error && <p className="mb-3 rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}
      {success && (
        <p className="mb-3 rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800">{success}</p>
      )}
    </>
  );
}

function ComplaintRow({ complaint }: { complaint: Complaint }) {
  return (
    <div className="flex justify-between gap-3 rounded-xl bg-slate-50 p-3">
      <div>
        <b className="text-sm">{complaint.title}</b>
        <p className="mt-1 text-xs text-slate-400">
          {complaint.complaint_number} · {nice(complaint.category)}
        </p>
      </div>
      <span className="h-fit rounded-full bg-emerald-50 px-2 py-1 text-[10px] font-bold text-emerald-700">
        {nice(complaint.status)}
      </span>
    </div>
  );
}

function ComplaintImages({ images, token }: { images: ImageInfo[]; token: string }) {
  const [sources, setSources] = useState<Record<number, string>>({});
  const [error, setError] = useState("");
  const imageIds = images.map((image) => image.id).join(",");

  useEffect(() => {
    let cancelled = false;
    const objectUrls: string[] = [];
    async function loadImages() {
      try {
        const loaded = await Promise.all(
          images.map(async (image) => {
            const response = await fetch(`${API}${image.url}`, {
              headers: { Authorization: `Bearer ${token}` },
            });
            if (!response.ok) throw new Error(`Could not load image ${image.name}`);
            const objectUrl = URL.createObjectURL(await response.blob());
            objectUrls.push(objectUrl);
            return [image.id, objectUrl] as const;
          }),
        );
        if (!cancelled) setSources(Object.fromEntries(loaded));
      } catch (cause) {
        if (!cancelled)
          setError(cause instanceof Error ? cause.message : "Could not load report images");
      }
    }
    loadImages();
    return () => {
      cancelled = true;
      objectUrls.forEach((url) => URL.revokeObjectURL(url));
    };
  }, [imageIds, token]);

  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {images.map((image) =>
        sources[image.id] ? (
          <a key={image.id} href={sources[image.id]} target="_blank" rel="noreferrer">
            <img
              src={sources[image.id]}
              alt={image.name}
              className="h-24 w-24 rounded-lg border object-cover"
            />
          </a>
        ) : null,
      )}
      {error && <p className="text-xs text-rose-600">{error}</p>}
    </div>
  );
}
