import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api.js';
import { fmtDate } from '../../labels.js';
import { Btn, Card, ErrorBox, Field, Loading, Notice, Select, useAction, useAsync } from '../../ui.jsx';

function Appeal({ a, reload }) {
  const [decision, setDecision] = useState('REJECT');
  const [reason, setReason] = useState('');
  const act = useAction(async () => { await api.post(`/staff/appeals/${a.id}/decision`, { decision, reason }); reload(); });
  return (
    <Card title={`اعتراض در پرونده ${a.reference_number}`}>
      <p>{a.party === 'REPORTER' ? 'گزارش‌دهنده' : 'طرف گزارش‌شده'} — {fmtDate(a.filed_at)}</p>
      <p style={{ whiteSpace: 'pre-wrap' }}>{a.reason}</p>
      <p><Link to={`/staff/complaints/${a.complaint_id}`}>مشاهده پرونده (فقط‌خواندنی)</Link></p>
      <form onSubmit={(e) => { e.preventDefault(); act.run(); }}>
        <div className="row">
          <Field label="تصمیم"><Select options={[['REJECT', 'رد اعتراض (تصمیم قبلی پابرجا)'], ['ACCEPT', 'پذیرش (بازبینی دوباره پرونده)']]} value={decision} onChange={(e) => setDecision(e.target.value)} /></Field>
          <Field label="دلیل (حداقل ۲۰ نویسه)"><input value={reason} onChange={(e) => setReason(e.target.value)} required minLength={20} /></Field>
        </div>
        <ErrorBox error={act.error} /><Btn type="submit" busy={act.busy}>ثبت تصمیم</Btn>
      </form>
    </Card>
  );
}

export default function Appeals() {
  const { data, error, loading, reload } = useAsync(() => api.get('/staff/appeals'), []);
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  return (
    <>
      <Notice>اعتراض را فقط کارشناسی غیر از رسیدگی‌کننده اولیه می‌بیند و تصمیم می‌گیرد. اگر اعتراض پذیرفته شود، پرونده به شما ارجاع می‌شود.</Notice>
      {data.length === 0 ? <Notice>اعتراض بازی وجود ندارد.</Notice> : data.map((a) => <Appeal key={a.id} a={a} reload={reload} />)}
    </>
  );
}
