import { useState } from 'react';
import { api } from '../../api.js';
import { fa, fmtDate } from '../../labels.js';
import { Badge, Btn, Card, ErrorBox, Field, KV, Notice, Select, useAction } from '../../ui.jsx';

export default function ActivityAdmin() {
  const [ident, setIdent] = useState('');
  const [d, setD] = useState(null);
  const [f, setF] = useState({ to_status: 'SUSPENDED', reason: '', scope: '' });
  const find = useAction(async () => setD(await api.get(`/staff/activity-ids/${encodeURIComponent(ident.trim())}`)));
  const change = useAction(async () => { await api.post(`/staff/activity-ids/${encodeURIComponent(d.identifier)}/status`, f); setD(await api.get(`/staff/activity-ids/${encodeURIComponent(d.identifier)}`)); });
  return (
    <>
      <Card title="جست‌وجوی شناسه فعالیت">
        <form onSubmit={(e) => { e.preventDefault(); find.run(); }}>
          <Field label="شناسه"><input className="mono" value={ident} onChange={(e) => setIdent(e.target.value)} placeholder="ACT-XXXXXXXXXX-X" required /></Field>
          <ErrorBox error={find.error} /><Btn type="submit" busy={find.busy}>جست‌وجو</Btn>
        </form>
      </Card>
      {d ? (
        <>
          <Card title={d.business_name}>
            <KV items={[['شناسه', <span key="i" className="mono">{d.identifier}</span>], ['وضعیت (نمایشی)', <Badge key="s" map="activity" value={d.status} />], ['وضعیت ذخیره‌شده', d.stored_status], ['اعتبار تا', fmtDate(d.expires_at)], ['محدوده تعلیق', d.status_scope]]} />
            <ul className="timeline">{d.history.map((h, k) => <li key={k}>{fa('activity', h.to_status)} — {h.reason} <span className="muted">{fmtDate(h.created_at)}</span></li>)}</ul>
          </Card>
          <Card title="تغییر وضعیت">
            <Notice tone="warn">هر تغییر با دلیل، عامل و زمان ثبت می‌شود. لغو برگشت‌ناپذیر است. اگر تغییر ناشی از یک شکایت است، آن را از طریق «تصمیم پرونده» انجام دهید تا شماره پرونده ثبت شود.</Notice>
            <form onSubmit={(e) => { e.preventDefault(); change.run(); }}>
              <div className="row">
                <Field label="وضعیت جدید"><Select options={[['SUSPENDED', 'تعلیق'], ['ACTIVE', 'بازگرداندن به فعال'], ['REVOKED', 'لغو']]} value={f.to_status} onChange={(e) => setF({ ...f, to_status: e.target.value })} /></Field>
                {f.to_status === 'SUSPENDED' ? <Field label="محدوده اثر تعلیق"><input value={f.scope} onChange={(e) => setF({ ...f, scope: e.target.value })} required minLength={3} /></Field> : null}
              </div>
              <Field label="دلیل (حداقل ۱۰ نویسه)"><textarea value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} required minLength={10} /></Field>
              <ErrorBox error={change.error} /><Btn type="submit" busy={change.busy} kind={f.to_status === 'REVOKED' ? 'danger' : ''}>ثبت</Btn>
            </form>
          </Card>
        </>
      ) : null}
    </>
  );
}
