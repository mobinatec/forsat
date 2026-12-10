import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Search, Sparkles, ShieldCheck, ArrowLeft, UserRound, LogIn, X } from "lucide-react";
import "./style.css";

const call = async (path, options = {}) => {
  const response = await fetch(path, {
    method: options.method || "GET",
    headers: { "Content-Type": "application/json", ...(options.token ? { Authorization: "Bearer " + options.token } : {}) },
    ...(options.body ? { body: JSON.stringify(options.body) } : {})
  });
  const data = response.status === 204 ? null : await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data?.detail || "درخواست انجام نشد.");
  return data;
};
const toman = value => value == null ? "توافقی" : new Intl.NumberFormat("fa-IR").format(Math.round(value / 10)) + " تومان";

function App() {
  const [categories, setCategories] = useState([]);
  const [services, setServices] = useState([]);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [token, setToken] = useState(sessionStorage.getItem("forsat_token") || "");
  const [phone, setPhone] = useState("+98");
  const [code, setCode] = useState("");
  const [debugCode, setDebugCode] = useState("");
  const [step, setStep] = useState(0);
  const [authOpen, setAuthOpen] = useState(false);
  const [selected, setSelected] = useState(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [notice, setNotice] = useState("");
  const [orders, setOrders] = useState([]);
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState("home");
  const [provider, setProvider] = useState(null);
  const [incoming, setIncoming] = useState([]);
  const [providerHeadline, setProviderHeadline] = useState("");
  const [providerBio, setProviderBio] = useState("");

  const refresh = async () => {
    try {
      const results = await Promise.all([call("/api/v1/categories"), call("/api/v1/services?page_size=60")]);
      setCategories(results[0].items || []);
      setServices(results[1].items || []);
    } catch (error) { setNotice("دریافت اطلاعات از API ناموفق بود: " + error.message); }
  };
  useEffect(() => { refresh(); }, []);
  const visible = services.filter(item => (!category || item.category_id === category) && (!query || (item.title + " " + (item.description || "")).includes(query)));

  const requestCode = async event => {
    event.preventDefault(); setBusy(true); setNotice("");
    try { const result = await call("/api/v1/auth/otp/request", { method: "POST", body: { phone } }); setDebugCode(result.debug_code || ""); setStep(1); }
    catch (error) { setNotice(error.message); } finally { setBusy(false); }
  };
  const verify = async event => {
    event.preventDefault(); setBusy(true);
    try {
      const result = await call("/api/v1/auth/otp/verify", { method: "POST", body: { phone, code } });
      sessionStorage.setItem("forsat_token", result.access_token); setToken(result.access_token); setAuthOpen(false); setStep(0); setNotice("ورود موفق بود.");
    } catch (error) { setNotice(error.message); } finally { setBusy(false); }
  };
  const order = async event => {
    event.preventDefault();
    if (!token) { setAuthOpen(true); return; }
    setBusy(true);
    try {
      await call("/api/v1/orders", { method: "POST", token, body: { category_id: selected.category_id, service_id: selected.id, title, description, request_mode: "marketplace" } });
      setSelected(null); setNotice("درخواست شما در سامانه ثبت شد.");
    } catch (error) { setNotice(error.message); } finally { setBusy(false); }
  };
  const showOrders = async () => {
    if (!token) { setAuthOpen(true); return; }
    try { setOrders(await call("/api/v1/orders", { token })); setPage("orders"); }
    catch (error) { setNotice(error.message); }
  };
  const logout = () => { sessionStorage.removeItem("forsat_token"); setToken(""); setProvider(null); setPage("home"); setNotice("از حساب خارج شدید."); };
  const openProvider = async () => {
    if (!token) { setAuthOpen(true); return; }
    try { setProvider(await call("/api/v1/providers/me", {token})); setIncoming(await call("/api/v1/provider/orders/incoming", {token})); setPage("provider"); }
    catch(error) { if (String(error.message).toLowerCase().includes("not found")) { setProvider(null); setPage("provider"); } else setNotice(error.message); }
  };
  const createProvider = async event => {
    event.preventDefault();
    try { const p=await call("/api/v1/providers/me",{method:"POST",token,body:{headline:providerHeadline,bio:providerBio}}); setProvider(p); setIncoming(await call("/api/v1/provider/orders/incoming",{token})); setNotice("پروفایل متخصص ایجاد شد و برای بررسی مدیر ثبت شد."); }
    catch(error) { setNotice(error.message); }
  };
  const refreshIncoming = async () => { try { setIncoming(await call("/api/v1/provider/orders/incoming",{token})); } catch(error) { setNotice(error.message); } };
  const setAvailability = async () => { try { setProvider(await call("/api/v1/providers/me/availability",{method:"PATCH",token,body:{is_accepting_orders:!provider.is_accepting_orders}})); } catch(error) { setNotice(error.message); } };
  const submitQuote = async (event,item) => { event.preventDefault(); const data=new FormData(event.currentTarget); try { await call("/api/v1/orders/"+item.id+"/quotes",{method:"POST",token,body:{price_rial:Math.round(Number(data.get("price"))*10),message:data.get("message")||""}}); setNotice("پیشنهاد قیمت ثبت شد."); refreshIncoming(); } catch(error) { setNotice(error.message); } };
  const providerAction = async (item,action) => { try { await call("/api/v1/orders/"+item.id+"/"+action,{method:"POST",token}); setNotice("وضعیت سفارش به‌روزرسانی شد."); refreshIncoming(); } catch(error) { setNotice(error.message); } };

  return <div className="app" dir="rtl">
    <header><a className="brand" onClick={() => setPage("home")}><span><Sparkles/></span><b>فرصت<small>خدمات، ساده‌تر از همیشه</small></b></a>
      <nav><button onClick={() => setPage("home")}>صفحه اصلی</button><button onClick={() => document.getElementById("catalog")?.scrollIntoView({ behavior: "smooth" })}>خدمات</button><button onClick={openProvider}>پنل متخصصان</button><button onClick={() => setNotice("پنل سازمانی در فاز بعدی همراه با مدل داده و API سازمانی پیاده‌سازی می‌شود.")}>سازمان‌ها</button></nav>
      {token ? <div className="actions"><button onClick={showOrders}><UserRound size={17}/> سفارش‌های من</button><button className="plain" onClick={logout}>خروج</button></div> : <button className="login" onClick={() => setAuthOpen(true)}><LogIn size={17}/> ورود / ثبت‌نام</button>}
    </header>
    {page === "provider" ? <main className="section provider-page"><label>فضای کاری متخصص</label><h1>پنل متخصصان</h1>
      {!provider ? <form className="provider-form" onSubmit={createProvider}><p>پروفایل حرفه‌ای خود را بسازید؛ وضعیت احراز تخصص برای بررسی مدیر ارسال می‌شود.</p><input value={providerHeadline} onChange={e=>setProviderHeadline(e.target.value)} minLength="3" required placeholder="عنوان حرفه‌ای"/><textarea value={providerBio} onChange={e=>setProviderBio(e.target.value)} rows="4" placeholder="معرفی و سوابق کاری"/><button className="primary">ایجاد پروفایل متخصص</button></form> : <>
      <div className="provider-summary"><div><b>{provider.headline}</b><small>وضعیت احراز: {provider.verification_status === "approved" ? "تأییدشده" : provider.verification_status === "rejected" ? "ردشده" : "در انتظار بررسی"}</small></div><button className="primary" onClick={setAvailability}>{provider.is_accepting_orders ? "توقف پذیرش سفارش" : "شروع پذیرش سفارش"}</button></div>
      <div className="provider-toolbar"><h2>درخواست‌های ورودی</h2><button onClick={refreshIncoming}>به‌روزرسانی</button></div>
      {incoming.length ? <div className="cards">{incoming.map(item=><article key={item.id}><h3>{item.title}</h3><p>{item.description || "بدون توضیحات"}</p><small>{item.status} · {item.request_mode}</small>{item.request_mode==="immediate" && item.assigned_provider_id==null && <button className="primary full" onClick={()=>providerAction(item,"accept")}>پذیرش درخواست فوری</button>}<form className="quote-form" onSubmit={e=>submitQuote(e,item)}><input name="price" type="number" min="0" required placeholder="قیمت پیشنهادی به تومان"/><textarea name="message" rows="2" placeholder="توضیحات پیشنهاد"/><button className="primary">ارسال پیشنهاد قیمت</button></form></article>)}</div> : <div className="empty">در حال حاضر درخواست جدیدی متناسب با خدمات شما وجود ندارد.</div>}</>}
    </main> : page === "home" ? <>
      <main>
        <section className="hero"><div><label>بازارگاه خدمات فرصت</label><h1>کارها را به متخصصان بسپار،<br/><em>با خیال آسوده.</em></h1><p>خدمات موردنیازت را جست‌وجو کن، درخواست ثبت کن و پیشنهادها را در یک سامانه پیگیری کن.</p>
          <div className="search"><Search/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="چه خدمتی نیاز داری؟"/><button onClick={() => document.getElementById("catalog")?.scrollIntoView({behavior:"smooth"})}>جست‌وجو <ArrowLeft size={16}/></button></div>
          <div className="trust"><span><ShieldCheck size={16}/> فرایند شفاف سفارش</span><span>ثبت درخواست آنلاین</span></div></div><div className="hero-art"><div><Sparkles size={76}/></div><b>یک فرصت خوب<br/>برای انجام کارها</b></div></section>
        <section className="section" id="catalog"><label>خدمات سامانه</label><h2>از کجا شروع کنیم؟</h2><p>دسته‌بندی موردنظرت را انتخاب کن.</p>
          <div className="categories">{categories.map(item => <button className={category === item.id ? "chosen" : ""} key={item.id} onClick={() => setCategory(category === item.id ? "" : item.id)}>{item.title}</button>)}</div>
          <h2 className="subhead">خدمات فعال</h2>
          {visible.length ? <div className="cards">{visible.map(item => <article key={item.id}><span className="symbol"><Sparkles/></span><h3>{item.title}</h3><p>{item.description || "جزئیات خدمت را مشاهده و درخواست خود را ثبت کنید."}</p><div className="card-bottom"><b>{toman(item.base_price_rial)}</b><button onClick={() => {setSelected(item);setTitle(item.title);}}>ثبت درخواست <ArrowLeft size={15}/></button></div></article>)}</div> : <div className="empty">{services.length ? "خدمتی مطابق جست‌وجوی شما پیدا نشد." : "در حال حاضر خدمتی از API دریافت نشده است. داده ساختگی نمایش داده نمی‌شود."}</div>}
        </section>
      </main>
    </> : <main className="section"><label>حساب کاربری</label><h1>سفارش‌های من</h1>{orders.length ? <div className="cards">{orders.map(item => <article key={item.id}><h3>{item.title}</h3><p>{item.description}</p><b>{item.status}</b></article>)}</div> : <div className="empty">هنوز سفارشی ثبت نکرده‌اید.</div>}</main>}
    <footer><b>فرصت</b><span>بازارگاه خدمات آنلاین و حضوری</span><small>© تمامی حقوق محفوظ است.</small></footer>
    {notice && <aside role="status">{notice}<button onClick={() => setNotice("")}><X size={15}/></button></aside>}
    {authOpen && <div className="overlay" onClick={() => setAuthOpen(false)}><form className="modal" onSubmit={step ? verify : requestCode} onClick={e => e.stopPropagation()}><button type="button" className="close" onClick={() => setAuthOpen(false)}><X/></button><span className="symbol"><LogIn/></span><h2>{step ? "کد تأیید را وارد کنید" : "ورود به فرصت"}</h2><p>{step ? "کد شش‌رقمی پیامک‌شده را وارد کنید." : "شماره تلفن را همراه با کد کشور بنویسید."}</p>{step ? <><input value={code} onChange={e => setCode(e.target.value)} placeholder="کد شش‌رقمی" maxLength="6" required dir="ltr"/>{debugCode && <small className="debug">کد محیط توسعه: {debugCode}</small>}</> : <input value={phone} onChange={e => setPhone(e.target.value)} required dir="ltr"/>}<button className="primary" disabled={busy}>{step ? "تأیید و ورود" : "دریافت کد"}</button></form></div>}
    {selected && <div className="overlay" onClick={() => setSelected(null)}><form className="modal" onSubmit={order} onClick={e => e.stopPropagation()}><button type="button" className="close" onClick={() => setSelected(null)}><X/></button><label>ثبت درخواست</label><h2>{selected.title}</h2><input value={title} onChange={e => setTitle(e.target.value)} minLength="4" required placeholder="عنوان درخواست"/><textarea rows="4" value={description} onChange={e => setDescription(e.target.value)} placeholder="شرح درخواست و جزئیات کار"/><button className="primary" disabled={busy}>ثبت درخواست</button></form></div>}
  </div>;
}
createRoot(document.getElementById("root")).render(<React.StrictMode><App/></React.StrictMode>);
