import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { api, uploadFiles } from '../../api.js';
import { useAuth } from '../../auth.jsx';
import { fa, fmtDate } from '../../labels.js';
import { Badge, Btn, Card, ErrorBox, Field, KV, Loading, Notice, useAction, useAsync } from '../../ui.jsx';

const BY = { STAFF: 'کارشناس', REPORTER: 'شما (گزارش‌دهنده)', TARGET: 'شما (طرف گزارش‌شده)', SYSTEM: 'سامانه' };

function Detail({ data, reload }) {
  const { user } = useAuth();
  const [text, setText] = useState('');
  const [files, setFiles] = useState([]);
  const [reason, setReason] = useState('');
  const respond = useAction(async () => {
    const document_ids = user && files.length ? await uploadFiles(files, 'COMPLAINT_EVIDENCE') : [];
    await api.post(`/complaints/${data.reference_number}/response`, { text, document_ids });
    setText(''); setFiles([]); reload();
  });
  const appeal = useAction(async () => { await api.post(`/complaints/${data.reference_number}/appeal`, { reason }); setReason(''); reload(); });
  const canRespond = ['TRIAGED', 'UNDER_INVESTIGATION', 'WAITING_FOR_EVIDENCE'].includes(data.status);
  return (
    <>
      <Card title={`پرونده ${data.reference_number}`}>
        <KV items={[['وضعیت', <Badge key="s" map="complaint" value={data.status} />], ['ثبت', fmtDate(data.created_at)], ['آخرین تغییر', fmtDate(data.updated_at)],
          ['موضوع', data.category ? fa('category', data.category) : null], ['نقش شما', data.my_role ? (data.my_role === 'REPORTER' ? 'گزارش‌دهنده' : 'طرف گزارش‌شده') : null]]} />
        {data.description ? <p style={{ whiteSpace: 'pre-wrap' }}>{data.description}</p> : null}
        {!data.my_role ? <Notice>برای دیدن جزئیات، با حساب کاربری مرتبط با این پرونده وارد شوید. بدون ورود فقط وضعیت نمایش داده می‌شود.</Notice> : null}
      </Card>
      {data.outcome ? (
        <Card title="نتیجه">
          <p><strong>{fa('outcome', data.outcome)}</strong></p><p style={{ whiteSpace: 'pre-wrap' }}>{data.summary}</p>
        </Card>
      ) : null}
      {data.actions && data.actions.length ? (
        <Card title="روند رسیدگی">
          <ul className="timeline">{data.actions.map((a, i) => <li key={i}><strong>{BY[a.by] || a.by}</strong> <span className="muted">{fmtDate(a.created_at)}</span><div style={{ whiteSpace: 'pre-wrap' }}>{a.note}</div></li>)}</ul>
        </Card>
      ) : null}
      {data.my_role && canRespond ? (
        <Card title="ثبت پاسخ یا مستندات">
          <form onSubmit={(e) => { e.preventDefault(); respond.run(); }}>
            <Field label="توضیحات"><textarea value={text} onChange={(e) => setText(e.target.value)} required minLength={10} /></Field>
            <Field label="پیوست (اختیاری)"><input type="file" multiple accept="image/jpeg,image/png,application/pdf" onChange={(e) => setFiles(Array.from(e.target.files || []).slice(0, 10))} /></Field>
            <ErrorBox error={respond.error} /><Btn type="submit" busy={respond.busy}>ثبت</Btn>
          </form>
        </Card>
      ) : null}
      {data.appeal && data.appeal.can_appeal ? (
        <Card title="اعتراض به نتیجه">
          <p className="muted">مهلت اعتراض تا {fmtDate(data.appeal.deadline)}؛ هر طرف فقط یک بار می‌تواند اعتراض کند و کارشناس دیگری بررسی می‌کند.</p>
          <form onSubmit={(e) => { e.preventDefault(); appeal.run(); }}>
            <Field label="دلیل اعتراض (حداقل ۲۰ نویسه)"><textarea value={reason} onChange={(e) => setReason(e.target.value)} required minLength={20} /></Field>
            <ErrorBox error={appeal.error} /><Btn type="submit" busy={appeal.busy}>ثبت اعتراض</Btn>
          </form>
        </Card>
      ) : null}
    </>
  );
}

export default function Track() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const ref = (params.get('ref') || '').trim().toUpperCase();
  const [input, setInput] = useState(ref);
  const { data, error, loading, reload } = useAsync(() => (ref ? api.get(`/complaints/${encodeURIComponent(ref)}`) : Promise.resolve(null)), [ref]);
  return (
    <>
      <Card title="پیگیری شکایت">
        <form onSubmit={(e) => { e.preventDefault(); nav(`/track?ref=${encodeURIComponent(input.trim())}`); }}>
          <Field label="شماره پیگیری"><input className="mono" value={input} onChange={(e) => setInput(e.target.value)} placeholder="CMP-XXXXXXXXXXXX" /></Field>
          <Btn type="submit">نمایش وضعیت</Btn>
        </form>
      </Card>
      {ref && loading ? <Loading /> : null}
      {error ? (error.status === 404 ? <Notice tone="bad">پرونده‌ای با این شماره پیدا نشد.</Notice> : <ErrorBox error={error} />) : null}
      {data ? <Detail data={data} reload={reload} /> : null}
    </>
  );
}
