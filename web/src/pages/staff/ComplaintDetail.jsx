import { useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../../api.js';
import { useAuth } from '../../auth.jsx';
import { fa, fmtDate } from '../../labels.js';
import { Badge, Btn, Card, DocViewer, ErrorBox, Field, KV, Loading, Notice, Select, Table, useAction, useAsync } from '../../ui.jsx';

const BY = { STAFF: 'کارشناس', REPORTER: 'گزارش‌دهنده', TARGET: 'طرف گزارش‌شده', SYSTEM: 'سامانه' };
const AUD = { INTERNAL: 'داخلی', REPORTER: 'فقط گزارش‌دهنده', TARGET: 'فقط طرف گزارش‌شده', ALL: 'همه' };

export default function ComplaintDetail() {
  const { id } = useParams();
  const { hasRole } = useAuth();
  const { data: d, error, loading, reload } = useAsync(() => api.get(`/staff/complaints/${id}`), [id]);
  const post = (path) => async (body) => { await api.post(`/staff/complaints/${id}/${path}`, body); reload(); };
  const triage = useAction(post('triage'));
  const start = useAction(post('start'));
  const info = useAction(post('request-info'));
  const note = useAction(post('note'));
  const decide = useAction(post('decision'));
  const [t, setT] = useState({ outcome: 'ACCEPT', reason: '' });
  const [i, setI] = useState({ party: 'TARGET', note: '' });
  const [n, setN] = useState('');
  const [x, setX] = useState({ outcome: 'UPHELD', reason: '', summary: '', action: 'NONE', scope: '' });

  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  const live = ['UNDER_INVESTIGATION', 'WAITING_FOR_EVIDENCE'].includes(d.status);
  return (
    <>
      <Card title={`پرونده ${d.reference_number}`}>
        <KV items={[['وضعیت', <Badge key="s" map="complaint" value={d.status} />], ['موضوع', fa('category', d.category)], ['اولویت', d.priority === 'HIGH' ? 'بالا' : 'عادی'], ['ثبت', fmtDate(d.created_at)],
          ['گزارش‌دهنده', d.reporter.type === 'ANONYMOUS' ? 'ناشناس' : `کاربر ثبت‌نام‌شده${d.reporter.display_name ? ` (${d.reporter.display_name})` : ''}`], ['راه تماس (ناشناس)', d.reporter.contact],
          ['کسب‌وکار', d.target.business_name], ['صفحه', d.target.handle ? `${fa('platform', d.target.platform)}: ${d.target.handle}` : null],
          ['نتیجه', d.outcome ? fa('outcome', d.outcome) : null], ['اقدام اعمال‌شده', d.action_applied && d.action_applied !== 'NONE' ? d.action_applied : null]]} />
        <p style={{ whiteSpace: 'pre-wrap' }}>{d.description}</p>
        {!d.target.business_id ? <Notice tone="warn">صفحه یا شناسه‌ای که برای هیچ کسب‌وکاری تأیید نشده؛ اقدام تعلیق/لغو ممکن نیست و طرف مقابل باخبر نمی‌شود.</Notice> : null}
      </Card>

      {d.evidence.length ? (
        <Card title="مستندات">
          <Table cols={[{ title: 'ارائه‌دهنده', render: (e) => (e.party === 'REPORTER' ? 'گزارش‌دهنده' : 'طرف گزارش‌شده') }, { title: 'حجم', render: (e) => `${Math.ceil(e.size / 1024)} KB` },
            { title: 'نمایش', render: (e) => <DocViewer path={`/staff/complaints/${d.id}/evidence/${e.document_id}/content`} mime={e.mime} /> }]} rows={d.evidence.map((e) => ({ ...e, id: e.document_id }))} />
        </Card>
      ) : null}

      <Card title="روند و یادداشت‌ها">
        <ul className="timeline">{d.actions.map((a, k) => <li key={k}><strong>{BY[a.by] || a.by}</strong> ({AUD[a.audience]}) <span className="muted">{fmtDate(a.created_at)}</span><div style={{ whiteSpace: 'pre-wrap' }}>{a.note}</div></li>)}</ul>
        {d.appeals.length ? <Notice tone="warn">اعتراض‌ها: {d.appeals.map((a) => `${a.party === 'REPORTER' ? 'گزارش‌دهنده' : 'طرف گزارش‌شده'} (${a.status === 'OPEN' ? 'باز' : a.decision === 'ACCEPT' ? 'پذیرفته' : 'ردشده'}): ${a.reason}`).join(' | ')}</Notice> : null}
        {(live || d.status === 'TRIAGED') ? (
          <form onSubmit={(e) => { e.preventDefault(); note.run({ text: n }); setN(''); }}>
            <Field label="یادداشت داخلی (به طرف‌ها نمایش داده نمی‌شود)"><input value={n} onChange={(e) => setN(e.target.value)} required minLength={3} /></Field>
            <ErrorBox error={note.error} /><Btn type="submit" kind="secondary" busy={note.busy}>ثبت یادداشت</Btn>
          </form>
        ) : null}
      </Card>

      {d.status === 'SUBMITTED' ? (
        <Card title="ارزیابی اولیه">
          <form onSubmit={(e) => { e.preventDefault(); triage.run(t); }}>
            <Field label="نتیجه ارزیابی"><Select options={[['ACCEPT', 'پذیرش برای رسیدگی (طرف مقابل باخبر می‌شود)'], ['CLOSE_INVALID', 'بستن به‌دلیل نقص یا نامعتبر بودن (طرف مقابل باخبر نمی‌شود)']]} value={t.outcome} onChange={(e) => setT({ ...t, outcome: e.target.value })} /></Field>
            <Field label="دلیل (حداقل ۱۰ نویسه)"><textarea value={t.reason} onChange={(e) => setT({ ...t, reason: e.target.value })} required minLength={10} /></Field>
            <ErrorBox error={triage.error} /><Btn type="submit" busy={triage.busy}>ثبت</Btn>
          </form>
        </Card>
      ) : null}

      {d.status === 'TRIAGED' ? (
        <Card title="شروع رسیدگی"><ErrorBox error={start.error} /><Btn type="button" busy={start.busy} onClick={() => start.run()}>شروع رسیدگی</Btn></Card>
      ) : null}

      {d.status === 'UNDER_INVESTIGATION' ? (
        <>
          <Card title="درخواست اطلاعات یا مستندات">
            <form onSubmit={(e) => { e.preventDefault(); info.run(i); }}>
              <div className="row">
                <Field label="از چه کسی"><Select options={[['TARGET', 'طرف گزارش‌شده'], ['REPORTER', 'گزارش‌دهنده']]} value={i.party} onChange={(e) => setI({ ...i, party: e.target.value })} /></Field>
                <Field label="شرح درخواست (فقط برای همان طرف نمایش داده می‌شود)"><input value={i.note} onChange={(e) => setI({ ...i, note: e.target.value })} required minLength={10} /></Field>
              </div>
              <ErrorBox error={info.error} /><Btn type="submit" kind="secondary" busy={info.busy}>ارسال درخواست</Btn>
            </form>
          </Card>
          <Card title="ثبت تصمیم">
            <Notice tone="warn">شکایت به‌تنهایی اثبات تخلف نیست. اقدام تعلیق یا لغو فقط با «تأیید شکایت» و دلیل مستند ممکن است. لغو فقط با مدیر سامانه است.</Notice>
            <form onSubmit={(e) => { e.preventDefault(); decide.run(x); }}>
              <div className="row">
                <Field label="نتیجه"><Select options={[['UPHELD', 'شکایت وارد است'], ['NOT_UPHELD', 'شکایت وارد نیست'], ['INSUFFICIENT_EVIDENCE', 'مستندات کافی نیست']]} value={x.outcome} onChange={(e) => setX({ ...x, outcome: e.target.value, action: e.target.value === 'UPHELD' ? x.action : 'NONE' })} /></Field>
                <Field label="اقدام روی شناسه"><Select options={[['NONE', 'بدون اقدام'], ['SUSPEND', 'تعلیق'], ...(hasRole('ADMIN') ? [['REVOKE', 'لغو']] : [])]} value={x.action} disabled={x.outcome !== 'UPHELD' || !d.target.business_id} onChange={(e) => setX({ ...x, action: e.target.value })} /></Field>
              </div>
              {x.action === 'SUSPEND' ? <Field label="محدوده اثر تعلیق"><input value={x.scope} onChange={(e) => setX({ ...x, scope: e.target.value })} required minLength={3} /></Field> : null}
              <Field label="دلیل داخلی تصمیم (حداقل ۲۰ نویسه؛ فقط کارکنان می‌بینند)"><textarea value={x.reason} onChange={(e) => setX({ ...x, reason: e.target.value })} required minLength={20} /></Field>
              <Field label="خلاصه تصمیم برای طرف‌ها (حداقل ۱۰ نویسه؛ به هر دو طرف نمایش داده می‌شود)"><textarea value={x.summary} onChange={(e) => setX({ ...x, summary: e.target.value })} required minLength={10} /></Field>
              <ErrorBox error={decide.error} /><Btn type="submit" busy={decide.busy} kind={x.action === 'REVOKE' ? 'danger' : ''}>ثبت تصمیم</Btn>
            </form>
          </Card>
        </>
      ) : null}
    </>
  );
}
