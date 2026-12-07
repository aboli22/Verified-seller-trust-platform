import { useState } from 'react';
import { api, qs } from '../../api.js';
import { L, fa, fmtDate } from '../../labels.js';
import { Badge, Btn, Card, ErrorBox, Field, Loading, Notice, Select, Table, optionsOf, useAction, useAsync } from '../../ui.jsx';

function Manage({ u, reload }) {
  const [status, setStatus] = useState(u.account_status === 'ACTIVE' ? 'LOCKED' : 'ACTIVE');
  const [role, setRole] = useState('AUDITOR');
  const [action, setAction] = useState('GRANT');
  const [reason, setReason] = useState('');
  const st = useAction(async () => { await api.post(`/admin/users/${u.id}/status`, { status, reason }); setReason(''); reload(); });
  const rl = useAction(async () => { await api.post(`/admin/users/${u.id}/roles`, { role, action, reason }); setReason(''); reload(); });
  const rv = useAction(async () => { const r = await api.post(`/admin/users/${u.id}/sessions/revoke`, { reason }); setReason(''); return r; });
  return (
    <div className="notice">
      <Field label="دلیل (حداقل ۱۰ نویسه؛ برای هر سه اقدام زیر لازم و در ممیزی ثبت می‌شود)"><input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
      <div className="row">
        <div><Field label="وضعیت حساب"><Select options={optionsOf(L.account)} value={status} onChange={(e) => setStatus(e.target.value)} /></Field><Btn type="button" busy={st.busy} disabled={reason.trim().length < 10} onClick={() => st.run()}>اعمال وضعیت</Btn></div>
        <div>
          <Field label="نقش کارمندی"><Select options={optionsOf(L.role, ['ID_REVIEWER', 'CASE_REVIEWER', 'ADMIN', 'AUDITOR'])} value={role} onChange={(e) => setRole(e.target.value)} /></Field>
          <Field label="عملیات"><Select options={[['GRANT', 'دادن'], ['REVOKE', 'گرفتن']]} value={action} onChange={(e) => setAction(e.target.value)} /></Field>
          <Btn type="button" busy={rl.busy} disabled={reason.trim().length < 10} onClick={() => rl.run()}>اعمال نقش</Btn>
        </div>
        <div><Btn type="button" kind="danger" busy={rv.busy} disabled={reason.trim().length < 10} onClick={() => rv.run()}>خروج اجباری از همه نشست‌ها</Btn>{rv.done && rv.done.revoked !== undefined ? <p className="muted">{rv.done.revoked} نشست باطل شد.</p> : null}</div>
      </div>
      <ErrorBox error={st.error || rl.error || rv.error} />
      <p className="hint">قفل یا گرفتن نقش، همه نشست‌های کاربر را فوراً باطل می‌کند. نقش کارمندی فقط به کسی داده می‌شود که قبلاً با دستور create_staff رمز و تأیید دومرحله‌ای دارد. حساب خودتان را نمی‌توانید تغییر دهید.</p>
    </div>
  );
}

export default function Users() {
  const [q, setQ] = useState('');
  const [applied, setApplied] = useState('');
  const [open, setOpen] = useState(null);
  const list = useAsync(() => api.get(`/admin/users${qs({ query: applied })}`), [applied]);
  return (
    <>
      <Card title="جست‌وجوی کاربر">
        <Notice>جست‌وجو فقط با شماره موبایل یا ایمیل کامل ممکن است و شماره‌ها ماسک‌شده نمایش داده می‌شوند.</Notice>
        <form onSubmit={(e) => { e.preventDefault(); setApplied(q.trim()); setOpen(null); }}>
          <Field label="شماره موبایل یا ایمیل"><input className="mono" value={q} onChange={(e) => setQ(e.target.value)} /></Field>
          <Btn type="submit">جست‌وجو</Btn>
        </form>
      </Card>
      <Card title="نتایج">
        {list.loading ? <Loading /> : list.error ? <ErrorBox error={list.error} /> : (
          <>
            <Table cols={[
              { title: 'موبایل', render: (u) => <span className="mono">{u.phone}</span> }, { title: 'ایمیل', render: (u) => u.email || '—' },
              { title: 'وضعیت', render: (u) => <Badge map="account" value={u.account_status} /> }, { title: 'نقش‌ها', render: (u) => u.roles.map((r) => fa('role', r)).join('، ') },
              { title: 'MFA', render: (u) => (u.has_mfa ? 'دارد' : '—') }, { title: 'عضویت', render: (u) => fmtDate(u.created_at) },
              { title: '', render: (u) => <button type="button" className="btn secondary" onClick={() => setOpen(open === u.id ? null : u.id)}>مدیریت</button> },
            ]} rows={list.data.results} />
            {list.data.results.filter((u) => u.id === open).map((u) => <Manage key={u.id} u={u} reload={list.reload} />)}
          </>
        )}
      </Card>
    </>
  );
}
