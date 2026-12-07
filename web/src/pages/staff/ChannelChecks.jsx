import { useState } from 'react';
import { api } from '../../api.js';
import { fa, fmtDate, safeUrl } from '../../labels.js';
import { Btn, Card, ErrorBox, Field, Loading, Notice, Select, useAction, useAsync } from '../../ui.jsx';

function Check({ c, reload }) {
  const [decision, setDecision] = useState('CONFIRM');
  const [reason, setReason] = useState('');
  const act = useAction(async () => { await api.post(`/staff/channel-checks/${c.id}/decision`, { decision, reason }); reload(); });
  const url = safeUrl(c.url);
  return (
    <Card title={`${fa('platform', c.platform)}: ${c.handle}`}>
      <p>کسب‌وکار: {c.business_name} — ارسال: {fmtDate(c.submitted_at)}{c.account_status === 'DISPUTED' ? ' — (صفحه در اختلاف است)' : ''}</p>
      {url ? <p><a href={url} target="_blank" rel="noopener noreferrer nofollow">باز کردن صفحه در برگه جدید</a></p> : <p className="muted">نشانی خودکار برای این پلتفرم موجود نیست؛ صفحه را دستی بررسی کنید.</p>}
      <p>کدی که باید در بیو یا توضیحات صفحه دیده شود:</p>
      <div className="codebox mono">{c.expected_code}</div>
      <form onSubmit={(e) => { e.preventDefault(); act.run(); }}>
        <div className="row">
          <Field label="نتیجه"><Select options={[['CONFIRM', 'کد دیده شد (تأیید)'], ['REJECT', 'کد دیده نشد (رد)']]} value={decision} onChange={(e) => setDecision(e.target.value)} /></Field>
          <Field label="دلیل (حداقل ۱۰ نویسه)"><input value={reason} onChange={(e) => setReason(e.target.value)} required minLength={10} /></Field>
        </div>
        <ErrorBox error={act.error} /><Btn type="submit" busy={act.busy}>ثبت</Btn>
      </form>
    </Card>
  );
}

export default function ChannelChecks() {
  const { data, error, loading, reload } = useAsync(() => api.get('/staff/channel-checks'), []);
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  if (data.length === 0) return <Notice>موردی در انتظار بررسی نیست.</Notice>;
  return <>{data.map((c) => <Check key={c.id} c={c} reload={reload} />)}</>;
}
