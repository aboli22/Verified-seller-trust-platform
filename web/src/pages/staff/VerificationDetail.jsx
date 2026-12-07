import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { api } from '../../api.js';
import { fa, fmtDate } from '../../labels.js';
import { Badge, Btn, Card, DocViewer, ErrorBox, Field, KV, Loading, Notice, Select, Table, useAction, useAsync } from '../../ui.jsx';

export default function VerificationDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const { data, error, loading, reload } = useAsync(() => api.get(`/staff/verifications/${id}`), [id]);
  const claim = useAction(async () => { await api.post(`/staff/verifications/${id}/claim`); reload(); });
  const [decision, setDecision] = useState('APPROVE');
  const [reason, setReason] = useState('');
  const decide = useAction(async () => { await api.post(`/staff/verifications/${id}/decision`, { decision, reason }); nav('/staff/verifications'); });
  if (loading) return <Loading />;
  if (error) {
    return (
      <Card title="درخواست احراز هویت">
        {error.code === 'NOT_ASSIGNED' ? (
          <>
            <Notice tone="warn">این درخواست هنوز به شما ارجاع نشده است. با برداشتن آن، مشاهده اطلاعات هویتی برای شما ممکن و در ممیزی ثبت می‌شود.</Notice>
            <ErrorBox error={claim.error} />
            <Btn type="button" busy={claim.busy} onClick={() => claim.run()}>برداشتن درخواست</Btn>
          </>
        ) : <ErrorBox error={error} />}
      </Card>
    );
  }
  const d = data;
  return (
    <>
      <Card title="اطلاعات درخواست">
        <Notice tone="warn">اطلاعات هویتی محرمانه است؛ هر مشاهده در ممیزی ثبت می‌شود. از آن فقط برای همین بررسی استفاده کنید.</Notice>
        <KV items={[['وضعیت', <Badge key="s" map="verification" value={d.status} />], ['ثبت', fmtDate(d.submitted_at)], ['نوع', fa('person', d.person.person_type)], ['نام نمایشی', d.person.display_name],
          ['نام قانونی', d.identity.legal_name], ['کد ملی / شناسه ملی', <span key="n" className="mono">{d.identity.national_id}</span>], ['نشانی', d.identity.address], ['شماره ثبت', d.identity.registration_no]]} />
      </Card>
      <Card title="تطبیق چهره">
        <p>کد تصادفی که کاربر باید در عکس یا ویدیوی چهره نشان دهد:</p>
        <div className="codebox mono">{d.liveness_code || '—'}</div>
        <Table cols={[
          { title: 'نوع', render: (x) => fa('doc', x.kind) }, { title: 'حجم', render: (x) => `${Math.ceil(x.size / 1024)} KB` },
          { title: 'مدرک', render: (x) => <DocViewer path={`/staff/documents/${x.id}/content`} mime={x.mime} /> },
        ]} rows={d.documents} />
      </Card>
      {d.history && d.history.length ? (
        <Card title="تاریخچه"><ul className="timeline">{d.history.map((h, i) => <li key={i}>{fa('verification', h.to_status)} — {h.reason} <span className="muted">{fmtDate(h.created_at)}</span></li>)}</ul></Card>
      ) : null}
      {d.status === 'PENDING_VERIFICATION' ? (
        <Card title="تصمیم">
          <form onSubmit={(e) => { e.preventDefault(); decide.run(); }}>
            <Field label="تصمیم"><Select options={[['APPROVE', 'تأیید'], ['REJECT', 'رد'], ['REQUEST_INFO', 'درخواست اطلاعات تکمیلی']]} value={decision} onChange={(e) => setDecision(e.target.value)} /></Field>
            <Field label="دلیل (برای کاربر نمایش داده می‌شود؛ حداقل ۱۰ نویسه)"><textarea value={reason} onChange={(e) => setReason(e.target.value)} required minLength={10} /></Field>
            <ErrorBox error={decide.error} /><Btn type="submit" busy={decide.busy} kind={decision === 'REJECT' ? 'danger' : ''}>ثبت تصمیم</Btn>
          </form>
        </Card>
      ) : null}
    </>
  );
}
