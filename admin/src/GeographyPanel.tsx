import { FormEvent, useEffect, useMemo, useState } from "react";
import { MapPin, Plus, RefreshCw, Save, X } from "lucide-react";

type GeoUnit = {
  id: string;
  parent_id: string | null;
  unit_type: string;
  name: string;
  name_en?: string | null;
  normalized_name: string;
  code?: string | null;
  source: string;
  source_license?: string | null;
  centroid_latitude?: number | null;
  centroid_longitude?: number | null;
  sort_order: number;
  is_active: boolean;
};
type Draft = Omit<GeoUnit, "id" | "is_active">;
type Props = { token: string; onNotice: (text: string, error?: boolean) => void };
const types = [
  ["country", "کشور"], ["province", "استان"], ["county", "شهرستان"],
  ["district", "بخش"], ["city", "شهر"], ["village", "روستا"],
  ["tehran_region", "منطقه شهرداری تهران"], ["tehran_neighborhood", "محله تهران"],
];
const emptyDraft = (): Draft => ({
  parent_id: null, unit_type: "province", name: "", name_en: "",
  normalized_name: "", code: "", source: "manual-admin", source_license: "",
  centroid_latitude: null, centroid_longitude: null, sort_order: 0,
});
const typeLabel = (value: string) => types.find(([key]) => key === value)?.[1] || value;

export default function GeographyPanel({ token, onNotice }: Props) {
  const [items, setItems] = useState<GeoUnit[]>([]);
  const [draft, setDraft] = useState<Draft>(emptyDraft());
  const [editingId, setEditingId] = useState("");
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const headers = useMemo(() => ({
    Accept: "application/json", "Content-Type": "application/json",
    Authorization: "Bearer " + token,
  }), [token]);

  async function request(path: string, init: RequestInit = {}) {
    const response = await fetch(((import.meta as any).env.VITE_API_BASE_URL || "") + path, {
      ...init, headers: { ...headers, ...(init.headers || {}) },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "درخواست ناموفق بود.");
    return data;
  }
  async function load() {
    setBusy(true); setError("");
    try {
      const data = await request("/api/v1/admin/geo/units");
      setItems(data.items || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "دریافت محدوده‌های جغرافیایی ناموفق بود.");
    } finally { setBusy(false); }
  }
  useEffect(() => { void load(); }, [token]);

  function reset() { setDraft(emptyDraft()); setEditingId(""); }
  function edit(item: GeoUnit) {
    setEditingId(item.id);
    setDraft({
      parent_id: item.parent_id, unit_type: item.unit_type, name: item.name,
      name_en: item.name_en || "", normalized_name: item.normalized_name,
      code: item.code || "", source: item.source, source_license: item.source_license || "",
      centroid_latitude: item.centroid_latitude ?? null,
      centroid_longitude: item.centroid_longitude ?? null, sort_order: item.sort_order,
    });
  }
  function update<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft(current => ({ ...current, [key]: value }));
  }
  async function save(event: FormEvent) {
    event.preventDefault(); setBusy(true);
    const payload = {
      ...draft,
      parent_id: draft.parent_id || null,
      name: draft.name.trim(),
      normalized_name: draft.normalized_name.trim(),
      name_en: draft.name_en || null, code: draft.code || null,
      source: draft.source.trim(), source_license: draft.source_license || null,
    };
    try {
      await request(editingId ? "/api/v1/admin/geo/units/" + editingId : "/api/v1/admin/geo/units", {
        method: editingId ? "PUT" : "POST", body: JSON.stringify(payload),
      });
      onNotice(editingId ? "محدوده جغرافیایی ویرایش شد." : "محدوده جغرافیایی ثبت شد.");
      reset(); await load();
    } catch (e) {
      onNotice(e instanceof Error ? e.message : "ذخیره محدوده ناموفق بود.", true);
    } finally { setBusy(false); }
  }
  async function toggle(item: GeoUnit) {
    setBusy(true);
    try {
      await request("/api/v1/admin/geo/units/" + item.id + "/status?is_active=" + String(!item.is_active), { method: "PATCH" });
      onNotice(item.is_active ? "محدوده غیرفعال شد." : "محدوده فعال شد.");
      await load();
    } catch (e) {
      onNotice(e instanceof Error ? e.message : "تغییر وضعیت ناموفق بود.", true);
    } finally { setBusy(false); }
  }
  const visible = items.filter(item =>
    (filter === "all" || item.unit_type === filter) &&
    (item.name + " " + (item.code || "") + " " + item.normalized_name).toLowerCase().includes(query.toLowerCase())
  );
  return <section className="panel">
    <div className="panel-head"><div><h3><MapPin size={18}/> مدیریت جغرافیا و محدوده‌ها</h3><p>مدیریت سلسله‌مراتب کشور، استان، شهرستان، بخش، شهر، روستا و مناطق تهران؛ داده‌ها در پایگاه داده مشترک ذخیره می‌شوند.</p></div>
      <button className="outline" onClick={() => void load()} disabled={busy}><RefreshCw size={16}/> به‌روزرسانی</button>
    </div>
    <div className="geo-admin-layout">
      <form className="form-card" onSubmit={save}>
        <h4>{editingId ? "ویرایش محدوده" : "افزودن محدوده جدید"}</h4>
        <label>نوع محدوده</label><select value={draft.unit_type} onChange={e => update("unit_type", e.target.value)}>
          {types.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <label>نام فارسی</label><input required minLength={2} value={draft.name} onChange={e => {
          const name = e.target.value;
          setDraft(v => ({ ...v, name, normalized_name: v.normalized_name === v.name || !v.normalized_name ? name : v.normalized_name }));
        }}/>
        <label>نام انگلیسی (اختیاری)</label><input dir="ltr" value={draft.name_en || ""} onChange={e => update("name_en", e.target.value)}/>
        <label>نام نرمال‌شده برای جست‌وجو</label><input required minLength={2} value={draft.normalized_name} onChange={e => update("normalized_name", e.target.value)}/>
        <label>واحد والد</label><select value={draft.parent_id || ""} onChange={e => update("parent_id", e.target.value || null)}>
          <option value="">بدون والد / ریشه</option>
          {items.filter(x => x.id !== editingId).map(x => <option key={x.id} value={x.id}>{typeLabel(x.unit_type)} · {x.name}</option>)}
        </select>
        <label>کد رسمی / شناسه (اختیاری)</label><input dir="ltr" value={draft.code || ""} onChange={e => update("code", e.target.value)}/>
        <label>منبع داده</label><input required value={draft.source} onChange={e => update("source", e.target.value)}/>
        <label>مجوز منبع (اختیاری)</label><input value={draft.source_license || ""} onChange={e => update("source_license", e.target.value)}/>
        <div className="row-actions">
          <button className="primary compact" type="submit" disabled={busy}><Save size={15}/> {editingId ? "ذخیره تغییرات" : "ثبت محدوده"}</button>
          {editingId && <button className="outline" type="button" onClick={reset}><X size={15}/> انصراف</button>}
        </div>
      </form>
      <div className="geo-admin-list">
        <div className="toolbar">
          <input value={query} onChange={e => setQuery(e.target.value)} placeholder="جست‌وجوی نام یا کد"/>
          <select value={filter} onChange={e => setFilter(e.target.value)}><option value="all">همه نوع‌ها</option>{types.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select>
        </div>
        {error && <div className="error">{error}</div>}
        {busy && items.length === 0 ? <div className="empty"><RefreshCw className="spin"/> در حال دریافت...</div> :
          visible.length === 0 ? <div className="empty">محدوده‌ای مطابق جست‌وجو پیدا نشد.</div> :
          <div className="table-wrap"><table><thead><tr><th>محدوده</th><th>والد</th><th>منبع</th><th>وضعیت</th><th>عملیات</th></tr></thead><tbody>
            {visible.map(item => <tr key={item.id}>
              <td><b>{item.name}</b><small>{typeLabel(item.unit_type)}{item.code ? " · " + item.code : ""}</small></td>
              <td>{items.find(x => x.id === item.parent_id)?.name || "—"}</td><td>{item.source}</td>
              <td><span className={item.is_active ? "pill green" : "pill amber"}>{item.is_active ? "فعال" : "غیرفعال"}</span></td>
              <td><div className="row-actions"><button className="outline" onClick={() => edit(item)}>ویرایش</button><button className="outline" onClick={() => void toggle(item)} disabled={busy}>{item.is_active ? "غیرفعال‌سازی" : "فعال‌سازی"}</button></div></td>
            </tr>)}
          </tbody></table></div>}
      </div>
    </div>
  </section>;
}
