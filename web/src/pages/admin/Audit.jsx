import { useState } from 'react';
import { api, qs } from '../../api.js';
import { useAuth } from '../../auth.jsx';
import { fmtDate } from '../../labels.js';
import { Btn, Card, ErrorBox, Field, Loading, Notice, Pager, useAction, useAsync, useFields } from '../../ui.jsx';

export default function Audit() {
  const { hasRole } = useAuth();
  const [f, bind] = useFields({ action_prefix: '', entity_type: '', entity_id: '', actor_id: '', from: '', to: '' });
  const [applied, setApplied] = useState({});
  const [page, setPage] = useState(1);
  const list = useAsync(() => api.get(`/admin/audit-logs${qs({ ...applied, page })}`), [applied, page]);
  const verify = useAction(async () => api.get('/admin/audit-logs/verify'));
  return (
    <>
      <Card title="مشاهده ممیزی">
        <Notice>مشاهده ممیزی هم در همین ممیزی ثبت می‌شود.</Notice>
        <form onSubmit={(e) => { e.preventDefault(); setPage(1); setApplied({ ...f }); }}>
          <div className="row">
            <Field label="پیشوند رویداد"><input className="mono" placeholder="complaint." {...bind('action_prefix')} /></Field>
            <Field label="نوع موجودیت"><input className="mono" {...bind('entity_type')} /></Field>
            <Field label="شناسه موجودیت"><input className="mono" {...bind('entity_id')} /></Field>
            <Field label="شناسه عامل (UUID)"><input className="mono" {...bind('actor_id')} /></Field>
          </div>
          <div className="row">
            <Field label="از تاریخ (YYYY-MM-DD)"><input className="mono" placeholder="2026-10-01" {...bind('from')} /></Field>
            <Field label="تا تاریخ"><input className="mono" placeholder="2026-10-31" {...bind('to')} /></Field>
          </div>
          <Btn type="submit">اعمال فیلتر</Btn>
        </form>
      </Card>
      {hasRole('ADMIN') ? (
        <Card title="راستی‌آزمایی زنجیره هش">
          <p className="muted">کل زنجیره را پیمایش می‌کند و ممکن است در حجم بالا کند باشد.</p>
          <Btn type="button" kind="secondary" busy={verify.busy} onClick={() => verify.run()}>بررسی سلامت</Btn>
          <ErrorBox error={verify.error} />
          {verify.done && typeof verify.done === 'object' ? (verify.done.ok ? <Notice tone="ok">زنجیره سالم است.</Notice> : <Notice tone="bad">دستکاری یا ناسازگاری از رکورد شماره {verify.done.first_bad_id} دیده شد.</Notice>) : null}
        </Card>
      ) : null}
      <Card title="رویدادها">
        {list.loading ? <Loading /> : list.error ? <ErrorBox error={list.error} /> : (
          <>
            <div className="tablewrap">
              <table>
                <thead><tr><th>زمان</th><th>رویداد</th><th>موجودیت</th><th>عامل</th><th>IP</th><th>جزئیات</th></tr></thead>
                <tbody>
                  {list.data.results.map((r) => (
                    <tr key={r.id}>
                      <td>{fmtDate(r.created_at)}</td><td className="mono">{r.action}</td><td className="mono">{r.entity_type} {r.entity_id}</td>
                      <td className="mono">{r.actor_id ? r.actor_id.slice(0, 8) : '—'}</td><td className="mono">{r.ip || '—'}</td>
                      <td><details><summary>نمایش</summary><pre className="mono" style={{ whiteSpace: 'pre-wrap' }}>{JSON.stringify(r.metadata, null, 1)}</pre></details></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager page={page} setPage={setPage} hasNext={list.data.results.length >= 50} />
          </>
        )}
      </Card>
    </>
  );
}
