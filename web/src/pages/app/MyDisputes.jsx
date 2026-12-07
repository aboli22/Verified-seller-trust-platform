import { useState } from 'react';
import { api } from '../../api.js';
import { fa, fmtDate } from '../../labels.js';
import { Badge, Btn, Card, ErrorBox, Field, Loading, Notice, useAction, useAsync } from '../../ui.jsx';

const ROLE = { CLAIMANT: 'مدعی', EXISTING: 'دارنده فعلی تأیید' };
const RESULT = { CLAIMANT_WINS: 'مالکیت به مدعی تعلق گرفت', EXISTING_WINS: 'مالکیت دارنده قبلی ابقا شد', WITHDRAWN: 'ادعا پس گرفته شد' };

function Dispute({ d, reload }) {
  const [text, setText] = useState('');
  const respond = useAction(async () => { await api.post(`/disputes/${d.id}/response`, { text }); setText(''); reload(); });
  return (
    <Card title={`${fa('platform', d.platform)}: ${d.handle}`}>
      <p>نقش شما: <strong>{ROLE[d.my_role]}</strong> — وضعیت: <Badge map="complaint" value={d.status === 'OPEN' ? 'UNDER_INVESTIGATION' : 'DECIDED'} /> {d.status === 'OPEN' ? 'در حال رسیدگی' : 'تصمیم‌گیری شد'}</p>
      <p className="muted">ثبت: {fmtDate(d.opened_at)}</p>
      {d.status === 'DECIDED' ? <Notice>{RESULT[d.decision] || d.decision}{d.decision_reason ? ` — ${d.decision_reason}` : ''}</Notice> : null}
      {d.existing_response ? <p><strong>پاسخ ثبت‌شده:</strong> {d.existing_response}</p> : null}
      {d.status === 'OPEN' && d.my_role === 'EXISTING' ? (
        <form onSubmit={(e) => { e.preventDefault(); respond.run(); }}>
          <Field label="پاسخ شما و دلایل مالکیت" hint="مدارک و توضیحات مالکیت خود را بنویسید؛ هویت طرف مقابل به شما نمایش داده نمی‌شود."><textarea value={text} onChange={(e) => setText(e.target.value)} required minLength={10} /></Field>
          <ErrorBox error={respond.error} /><Btn type="submit" busy={respond.busy}>ثبت پاسخ</Btn>
        </form>
      ) : null}
      {d.status === 'OPEN' && d.my_role === 'CLAIMANT' ? <Notice tone="warn">{d.claimant_proof_passed ? 'اثبات کنترل صفحه شما ثبت شده و منتظر تصمیم کارشناس هستید.' : 'برای ادامه، از بخش کسب‌وکار، تأیید مالکیت صفحه را انجام دهید.'}</Notice> : null}
    </Card>
  );
}

export default function MyDisputes() {
  const { data, error, loading, reload } = useAsync(() => api.get('/disputes'), []);
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  if (data.length === 0) return <Notice>اختلاف مالکیتی ثبت نشده است.</Notice>;
  return <>{data.map((d) => <Dispute key={d.id} d={d} reload={reload} />)}</>;
}
