import { useEffect, useState } from "react";

type SupportCase = {
  id: string;
  created_by_phone?: string | null;
  created_by_name?: string | null;
  order_id?: string | null;
  subject: string;
  category: string;
  status: "open" | "in_progress" | "resolved" | "closed";
  priority: "low" | "normal" | "high" | "urgent";
  created_at: string;
  messages?: { id: string; author_name?: string | null; author_role?: string | null; body: string; created_at: string }[];
  assigned_to_user_id?: string | null;
};
type Assignee = { id: string; name: string };

const API = (import.meta as any).env.VITE_API_BASE_URL || "";
const statusLabel: Record<string, string> = { open: "جدید", in_progress: "در حال پیگیری", resolved: "پاسخ داده‌شده", closed: "بسته" };
const priorityLabel: Record<string, string> = { low: "کم", normal: "عادی", high: "زیاد", urgent: "فوری" };

export default function SupportPanel({ token, onNotice, initialCaseId = "" }: { token: string; onNotice: (text: string, error?: boolean) => void; initialCaseId?: string }) {
  const [items, setItems] = useState<SupportCase[]>([]);
  const [assignees, setAssignees] = useState<Assignee[]>([]);
  const [assigneeId, setAssigneeId] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const [detail, setDetail] = useState<SupportCase | null>(null);
  const [filter, setFilter] = useState("open");
  const [status, setStatus] = useState("in_progress");
  const [priority, setPriority] = useState("normal");
  const [reply, setReply] = useState("");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function request(path: string, init: RequestInit = {}) {
    const headers = new Headers({ Accept: "application/json", "Content-Type": "application/json", Authorization: "Bearer " + token });
    new Headers(init.headers).forEach((value, key) => headers.set(key, value));
    const response = await fetch(API + path, { ...init, headers });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "درخواست پشتیبانی ناموفق بود.");
    return data;
  }

  async function load() {
    setLoading(true);
    setError("");
    try {
      const data = await request("/api/v1/admin/support/cases?status=" + filter);
      setItems(data.items || []);
      if (selectedId && !(data.items || []).some((item: SupportCase) => item.id === selectedId)) {
        setSelectedId("");
        setDetail(null);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "دریافت پرونده‌ها ناموفق بود.");
    } finally {
      setLoading(false);
    }
  }

  async function openCase(id: string) {
    setSelectedId(id);
    setBusy(true);
    try {
      const data = await request("/api/v1/admin/support/cases/" + id);
      setDetail(data);
      setStatus(data.status);
      setPriority(data.priority);
      setAssigneeId(data.assigned_to_user_id || "");
    } catch (e) {
      onNotice(e instanceof Error ? e.message : "دریافت پرونده ناموفق بود.", true);
    } finally {
      setBusy(false);
    }
  }

  async function saveCase() {
    if (!detail) return;
    setBusy(true);
    try {
      const data = await request("/api/v1/admin/support/cases/" + detail.id, {
        method: "PATCH",
        body: JSON.stringify({ status, priority, ...(assigneeId ? { assigned_to_user_id: assigneeId } : {}), reason: "به‌روزرسانی وضعیت، اولویت و ارجاع پرونده پشتیبانی" }),
      });
      setDetail((current) => current ? { ...current, ...data } : data);
      await load();
      onNotice("وضعیت پرونده پشتیبانی ذخیره شد.");
    } catch (e) {
      onNotice(e instanceof Error ? e.message : "ذخیره پرونده ناموفق بود.", true);
    } finally {
      setBusy(false);
    }
  }

  async function sendReply() {
    if (!detail || reply.trim().length < 2) return;
    setBusy(true);
    try {
      await request("/api/v1/admin/support/cases/" + detail.id + "/messages", {
        method: "POST",
        body: JSON.stringify({ body: reply.trim() }),
      });
      setReply("");
      await openCase(detail.id);
      await load();
      onNotice("پاسخ برای ثبت‌کننده پرونده ارسال شد.");
    } catch (e) {
      onNotice(e instanceof Error ? e.message : "ارسال پاسخ ناموفق بود.", true);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void load();
    void request("/api/v1/admin/support/assignees").then((data) => setAssignees(data.items || [])).catch((e) => setError(e instanceof Error ? e.message : "دریافت مدیران ناموفق بود."));
  }, [token, filter]);
  useEffect(() => { if (initialCaseId) void openCase(initialCaseId); }, [initialCaseId]);

  return <section className="support-admin">
    <div className="support-admin-head">
      <div><h2>پشتیبانی و اختلاف‌ها</h2><p>پرونده‌های مشتریان و متخصصان را پیگیری و پاسخ‌ها را ثبت کنید.</p></div>
      <select value={filter} onChange={(e) => setFilter(e.target.value)}>
        <option value="open">پرونده‌های جدید</option>
        <option value="in_progress">در حال پیگیری</option>
        <option value="resolved">پاسخ داده‌شده</option>
        <option value="closed">بسته‌شده</option>
      </select>
    </div>
    {error && <div className="support-error">{error}</div>}
    <div className="support-admin-grid">
      <div className="support-case-list">
        {loading ? <p>در حال دریافت پرونده‌ها…</p> : items.length === 0 ? <p className="support-empty">پرونده‌ای در این وضعیت وجود ندارد.</p> : items.map((item) =>
          <button key={item.id} className={selectedId === item.id ? "support-case-item active" : "support-case-item"} onClick={() => void openCase(item.id)}>
            <strong>{item.subject}</strong>
            <span>{item.created_by_name || item.created_by_phone || "کاربر"} · {statusLabel[item.status]}</span>
            <small>{item.order_id ? "سفارش " + item.order_id.slice(0, 8) : "بدون سفارش مرتبط"} · اولویت {priorityLabel[item.priority]}</small>
          </button>
        )}
      </div>
      <div className="support-case-detail">
        {!detail ? <div className="support-empty">برای مشاهده گفتگو، یک پرونده را انتخاب کنید.</div> : <>
          <div className="support-detail-head">
            <div><h3>{detail.subject}</h3><p>{detail.created_by_name || detail.created_by_phone} · {detail.category} · {detail.order_id || "بدون سفارش مرتبط"}</p></div>
            <span className={"support-status " + detail.status}>{statusLabel[detail.status]}</span>
          </div>
          <div className="support-messages">
            {(detail.messages || []).map((message) => <article key={message.id} className={message.author_role === "admin" ? "support-message admin" : "support-message"}>
              <div><strong>{message.author_name || (message.author_role === "admin" ? "مدیر فرصت" : "کاربر")}</strong><time>{new Date(message.created_at).toLocaleString("fa-IR")}</time></div>
              <p>{message.body}</p>
            </article>)}
          </div>
          <div className="support-case-controls">
            <label>وضعیت<select value={status} onChange={(e) => setStatus(e.target.value)}><option value="open">جدید</option><option value="in_progress">در حال پیگیری</option><option value="resolved">پاسخ داده‌شده</option><option value="closed">بسته</option></select></label>
            <label>اولویت<select value={priority} onChange={(e) => setPriority(e.target.value)}><option value="low">کم</option><option value="normal">عادی</option><option value="high">زیاد</option><option value="urgent">فوری</option></select></label>
            <label>ارجاع به مدیر<select value={assigneeId} onChange={(e) => setAssigneeId(e.target.value)}><option value="">بدون تغییر مسئول</option>{assignees.map((person) => <option key={person.id} value={person.id}>{person.name}</option>)}</select></label>
            <button disabled={busy} onClick={() => void saveCase()}>ذخیره و ارجاع</button>
          </div>
          {detail.status !== "closed" && <div className="support-reply">
            <textarea value={reply} onChange={(e) => setReply(e.target.value)} rows={3} placeholder="پاسخ رسمی پشتیبانی را بنویسید…"/>
            <button disabled={busy || reply.trim().length < 2} onClick={() => void sendReply()}>ارسال پاسخ</button>
          </div>}
        </>}
      </div>
    </div>
  </section>;
}
