import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, BadgeCheck, Bell, BriefcaseBusiness, Check, ChevronLeft, Clock3, LayoutDashboard, LogOut, RefreshCw, Search, ShieldCheck, Users, X } from "lucide-react";

const API = (import.meta as any).env.VITE_API_BASE_URL || "https://forsat.mobinatec.ir";
type Provider = { id: string; user_id: string; phone: string; headline?: string; bio?: string; verification_status: string; created_at: string };
type Toast = { text: string; error?: boolean } | null;

export default function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem("forsat_admin_token") || "");
  const [phone, setPhone] = useState("+98");
  const [code, setCode] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [providers, setProviders] = useState<Provider[]>([]);
  const [filter, setFilter] = useState("pending");
  const [query, setQuery] = useState("");
  const [toast, setToast] = useState<Toast>(null);
  const [error, setError] = useState("");
  const headers = useMemo(() => ({ "Accept": "application/json", "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) }), [token]);

  const request = async (path: string, init: RequestInit = {}) => {
    const mergedHeaders = new Headers(headers);
    new Headers(init.headers).forEach((value, key) => mergedHeaders.set(key, value));
    const response = await fetch(API + path, { ...init, headers: mergedHeaders });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "درخواست با خطا مواجه شد.");
    return data;
  };
  const load = useCallback(async () => {
    if (!token) return;
    setBusy(true); setError("");
    try { const data = await request(`/api/v1/admin/providers?verification_status=${filter}`); setProviders(data.items || []); }
    catch (e) { setError(e instanceof Error ? e.message : "خطای دریافت اطلاعات"); }
    finally { setBusy(false); }
  }, [token, filter]);
  useEffect(() => { void load(); }, [load]);

  async function sendOtp() {
    setBusy(true); setError("");
    try { await request("/api/v1/auth/otp/request", { method: "POST", body: JSON.stringify({ phone }) }); setOtpSent(true); setToast({ text: "کد ورود ارسال شد." }); }
    catch (e) { setError(e instanceof Error ? e.message : "ارسال کد ناموفق بود."); }
    finally { setBusy(false); }
  }
  async function verifyOtp() {
    setBusy(true); setError("");
    try {
      const data = await request("/api/v1/auth/otp/verify", { method: "POST", body: JSON.stringify({ phone, code }) });
      const next = data.access_token as string;
      if (!next) throw new Error("توکن ورود در پاسخ سرور وجود ندارد.");
      sessionStorage.setItem("forsat_admin_token", next); setToken(next);
    } catch (e) { setError(e instanceof Error ? e.message : "ورود ناموفق بود."); }
    finally { setBusy(false); }
  }
  async function review(item: Provider, status: "approved" | "rejected") {
    try {
      await request(`/api/v1/admin/providers/${item.id}/verification`, { method: "PATCH", body: JSON.stringify({ verification_status: status }) });
      setToast({ text: status === "approved" ? "متخصص تأیید شد." : "درخواست متخصص رد شد." });
      await load();
    } catch (e) { setToast({ text: e instanceof Error ? e.message : "ثبت تصمیم ناموفق بود.", error: true }); }
  }
  function logout() { sessionStorage.removeItem("forsat_admin_token"); setToken(""); setProviders([]); }
  const visible = providers.filter(p => [p.headline, p.phone, p.bio].join(" ").toLowerCase().includes(query.toLowerCase()));

  if (!token) return <main className="login-shell"><div className="login-art"><div className="brand"><span className="brand-mark">ف</span><span>فرصت</span></div><div><span className="eyebrow">WORKSPACE / ADMIN</span><h1>مدیریت هوشمند<br/>بازار خدمات</h1><p>از اینجا کیفیت تجربه مشتری و متخصصان فرصت را مدیریت کن.</p></div><div className="login-foot">سامانه مدیریت فرصت · نسخه آزمایشی</div></div><section className="login-card"><div className="mini-logo"><ShieldCheck size={25}/></div><h2>ورود مدیر سیستم</h2><p>برای ادامه، شماره موبایل مدیر را تأیید کن.</p><label>شماره موبایل</label><input dir="ltr" value={phone} onChange={e=>setPhone(e.target.value)} placeholder="+98912..." disabled={otpSent}/>{otpSent && <><label>کد یک‌بارمصرف</label><input dir="ltr" value={code} onChange={e=>setCode(e.target.value)} maxLength={6} placeholder="کد شش‌رقمی"/></>}<button className="primary full" disabled={busy || (otpSent && code.length !== 6)} onClick={otpSent ? verifyOtp : sendOtp}>{busy ? "در حال انجام..." : otpSent ? "تأیید و ورود" : "دریافت کد ورود"}</button>{error && <div className="error">{error}</div>}<small>ورود فقط برای حساب‌هایی با نقش مدیر مجاز است.</small></section></main>;

  return <div className="app-shell"><aside className="sidebar"><div className="brand"><span className="brand-mark">ف</span><span>فرصت</span></div><div className="side-caption">فضای مدیریت</div><div className="nav-item active"><LayoutDashboard size={18}/> نمای کلی</div><div className="nav-item"><Users size={18}/> متخصصان و تأیید هویت</div><div className="nav-item muted"><BriefcaseBusiness size={18}/> خدمات و دسته‌بندی‌ها</div><div className="nav-item muted"><Activity size={18}/> سفارش‌ها و عملیات</div><div className="side-bottom"><div className="admin-chip"><span className="avatar">م</span><div><b>مدیر فرصت</b><small>دسترسی مدیریتی</small></div></div><button className="logout" onClick={logout}><LogOut size={17}/> خروج از حساب</button></div></aside><main className="main"><header className="topbar"><div><span className="eyebrow">پنل مدیریت / نمای کلی</span><h1>سلام، خوش آمدی 👋</h1><p>وضعیت بررسی متخصصان را از اینجا مدیریت کن.</p></div><button className="icon-btn" onClick={()=>void load()} title="به‌روزرسانی"><RefreshCw size={18}/></button></header><section className="welcome"><div><span className="welcome-tag">مرکز عملیات فرصت</span><h2>کیفیت خدمات، با انتخاب‌های دقیق ساخته می‌شود.</h2><p>درخواست‌های عضویت متخصصان را بررسی و وضعیت تأیید را ثبت کن.</p></div><div className="welcome-icon"><ShieldCheck size={58}/></div></section><section className="stats"><article><span className="stat-icon mint"><Users/></span><div><small>در صف بررسی</small><strong>{filter === "pending" ? providers.length : "—"}</strong><em>بر اساس فیلتر انتخاب‌شده</em></div></article><article><span className="stat-icon blue"><BadgeCheck/></span><div><small>وضعیت فهرست</small><strong>{filter === "approved" ? "تأییدشده" : filter === "rejected" ? "ردشده" : "در انتظار"}</strong><em>فهرست زنده از سرور</em></div></article><article><span className="stat-icon amber"><Clock3/></span><div><small>آخرین بروزرسانی</small><strong>{new Date().toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit" })}</strong><em>با تازه‌سازی قابل تغییر است</em></div></article></section><section className="panel"><div className="panel-head"><div><h3>مدیریت تأیید متخصصان</h3><p>بررسی اطلاعات پروفایل و ثبت نتیجه احراز صلاحیت</p></div><button className="outline" onClick={()=>void load()} disabled={busy}><RefreshCw size={16}/> بروزرسانی</button></div><div className="toolbar"><div className="tabs">{[["pending","در انتظار"],["approved","تأییدشده"],["rejected","ردشده"]].map(([key,label])=><button key={key} className={filter===key?"tab active-tab":"tab"} onClick={()=>setFilter(key)}>{label}</button>)}</div><div className="search"><Search size={17}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="جست‌وجوی نام یا شماره"/></div></div>{error && <div className="error">{error}</div>}{busy ? <div className="empty"><RefreshCw className="spin"/> در حال دریافت اطلاعات...</div> : visible.length === 0 ? <div className="empty"><Users size={36}/><b>موردی برای نمایش وجود ندارد</b><span>با تغییر فیلتر یا جست‌وجو دوباره بررسی کن.</span></div> : <div className="provider-list">{visible.map(p=><article className="provider" key={p.id}><div className="provider-avatar">{(p.headline || "م").slice(0,1)}</div><div className="provider-info"><div className="provider-title"><b>{p.headline || "متخصص بدون عنوان"}</b><span className={p.verification_status==="approved"?"pill green":p.verification_status==="rejected"?"pill red":"pill amber"}>{p.verification_status==="approved"?"تأییدشده":p.verification_status==="rejected"?"ردشده":"در انتظار بررسی"}</span></div><span>{p.phone}</span><p>{p.bio || "توضیحی برای این پروفایل ثبت نشده است."}</p><small>ثبت‌نام: {new Date(p.created_at).toLocaleDateString("fa-IR")}</small></div><div className="provider-actions">{filter==="pending" ? <><button className="approve" onClick={()=>void review(p,"approved")}><Check size={16}/> تأیید</button><button className="reject" onClick={()=>void review(p,"rejected")}><X size={16}/> رد درخواست</button></> : <span className="muted-action">جزئیات پروفایل <ChevronLeft size={16}/></span>}</div></article>)}</div>}</section><footer>فرصت · ابزارهای مدیریت و نظارت بر بازار خدمات</footer></main>{toast && <div className={toast.error?"toast toast-error":"toast"}>{toast.text}<button onClick={()=>setToast(null)}><X size={16}/></button></div>}</div>;
}