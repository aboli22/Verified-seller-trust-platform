import { useState } from 'react';
import { api } from '../../api.js';
import { fmtDate } from '../../labels.js';
import { Badge, Btn, Card, CopyBox, ErrorBox, Field, Loading, Notice, Select, Table, useAction, useAsync } from '../../ui.jsx';

const SCOPES = [['activity:read', 'استعلام شناسه فعالیت'], ['account:read', 'استعلام وضعیت صفحه']];

function Row({ c, reload, onKey }) {
  const [reason, setReason] = useState('');
  const [status, setStatus] = useState(c.client_status === 'ACTIVE' ? 'SUSPENDED' : 'ACTIVE');
  const [usage, setUsage] = useState(null);
  const change = useAction(async () => { await api.post(`/admin/api-clients/${c.id}/status`, { status, reason }); setReason(''); reload(); });
  const rotate = useAction(async () => { onKey(await api.post(`/admin/api-clients/${c.id}/rotate`)); reload(); });
  const loadUsage = useAction(async () => setUsage(await api.get(`/admin/api-clients/${c.id}/usage?days=30`)));
  const revoked = c.client_status === 'REVOKED';
  return (
    <div className="notice">
      <strong>{c.client_name}</strong> <Badge map="client" value={c.client_status} /> <span className="mono muted">{c.key_prefix}…</span>
      <p className="muted">دسترسی: {c.scopes.join('، ')} — سقف {c.rate_limit_per_min}/دقیقه — IP مجاز: {c.allowed_ips.length ? c.allowed_ips.join('، ') : 'بدون محدودیت'} — امروز: {c.calls_today} درخواست — آخرین استفاده: {fmtDate(c.last_used_at)}</p>
      {!revoked ? (
        <>
          <div className="row">
            <Field label="وضعیت"><Select options={[['SUSPENDED', 'تعلیق'], ['ACTIVE', 'فعال'], ['REVOKED', 'ابطال دائمی']]} value={status} onChange={(e) => setStatus(e.target.value)} /></Field>
            <Field label="دلیل (حداقل ۱۰ نویسه)"><input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          </div>
          <div className="actions">
            <Btn type="button" busy={change.busy} disabled={reason.trim().length < 10} kind={status === 'REVOKED' ? 'danger' : ''} onClick={() => change.run()}>اعمال</Btn>
            <Btn type="button" kind="secondary" busy={rotate.busy} onClick={() => { if (window.confirm('کلید فعلی از همین لحظه کار نخواهد کرد. ادامه می‌دهید؟')) rotate.run(); }}>چرخش کلید</Btn>
            <Btn type="button" kind="secondary" busy={loadUsage.busy} onClick={() => loadUsage.run()}>مصرف ۳۰ روز</Btn>
          </div>
        </>
      ) : null}
      <ErrorBox error={change.error || rotate.error || loadUsage.error} />
      {usage ? <Table cols={[{ title: 'روز', render: (u) => u.day }, { title: 'درخواست', render: (u) => u.calls }, { title: 'خطا', render: (u) => u.errors }]} rows={usage.map((u) => ({ ...u, id: u.day }))} empty="مصرفی ثبت نشده است." /> : null}
    </div>
  );
}

export default function Clients() {
  const list = useAsync(() => api.get('/admin/api-clients'), []);
  const [name, setName] = useState('');
  const [scopes, setScopes] = useState({ 'activity:read': true, 'account:read': false });
  const [rate, setRate] = useState(60);
  const [ips, setIps] = useState('');
  const [days, setDays] = useState('');
  const [issued, setIssued] = useState(null);
  const create = useAction(async () => {
    const body = { client_name: name, scopes: Object.keys(scopes).filter((k) => scopes[k]), rate_limit_per_min: Number(rate), allowed_ips: ips.split(/[\s,]+/).filter(Boolean) };
    if (days) body.expires_in_days = Number(days);
    setIssued(await api.post('/admin/api-clients', body)); setName(''); list.reload();
  });
  if (list.loading) return <Loading />;
  if (list.error) return <ErrorBox error={list.error} />;
  return (
    <>
      {issued ? (
        <Card title={`کلید ${issued.client_name}`}>
          <Notice tone="warn">{issued.api_key_notice} آن را همین حالا در جای امن به همکار تحویل دهید.</Notice>
          <CopyBox text={issued.api_key} />
          <Btn type="button" kind="secondary" onClick={() => setIssued(null)}>کلید را ذخیره کردم</Btn>
        </Card>
      ) : null}
      <Card title="سامانه‌های همکار">
        {list.data.length === 0 ? <p className="muted">هنوز سامانه‌ای تعریف نشده است.</p> : list.data.map((c) => <Row key={c.id} c={c} reload={list.reload} onKey={(r) => setIssued(r)} />)}
      </Card>
      <Card title="تعریف سامانه همکار جدید">
        <form onSubmit={(e) => { e.preventDefault(); create.run(); }}>
          <div className="row">
            <Field label="نام سامانه"><input value={name} onChange={(e) => setName(e.target.value)} required minLength={3} /></Field>
            <Field label="سقف درخواست در دقیقه"><input type="number" min="1" max="600" value={rate} onChange={(e) => setRate(e.target.value)} /></Field>
            <Field label="اعتبار کلید (روز، اختیاری)"><input type="number" min="1" max="730" value={days} onChange={(e) => setDays(e.target.value)} /></Field>
          </div>
          <Field label="دسترسی‌ها">
            {SCOPES.map(([k, l]) => <label key={k} style={{ display: 'block' }}><input type="checkbox" checked={!!scopes[k]} onChange={(e) => setScopes({ ...scopes, [k]: e.target.checked })} /> {l} <span className="mono muted">({k})</span></label>)}
          </Field>
          <Field label="IP یا شبکه‌های مجاز (اختیاری؛ با فاصله یا ویرگول جدا کنید)"><input className="mono" value={ips} onChange={(e) => setIps(e.target.value)} placeholder="203.0.113.10, 198.51.100.0/24" /></Field>
          <ErrorBox error={create.error} /><Btn type="submit" busy={create.busy}>ساخت و دریافت کلید</Btn>
        </form>
      </Card>
    </>
  );
}
