import { useState } from 'react';
import { api } from '../../api.js';
import { fa, fmtDate } from '../../labels.js';
import { Badge, Btn, Card, ErrorBox, Field, KV, Loading, Notice, Select, useAction, useAsync } from '../../ui.jsx';

function Dispute({ d, reload }) {
  const [open, setOpen] = useState(false);
  const detail = useAsync(() => (open ? api.get(`/staff/disputes/${d.id}`) : Promise.resolve(null)), [open, d.id]);
  const [decision, setDecision] = useState('EXISTING_WINS');
  const [reason, setReason] = useState('');
  const act = useAction(async () => { await api.post(`/staff/disputes/${d.id}/decision`, { decision, reason }); reload(); });
  return (
    <Card title={`${fa('platform', d.platform)}: ${d.handle}`}>
      <KV items={[['ثبت', fmtDate(d.opened_at)], ['اثبات کنترل توسط مدعی', d.claimant_proof_passed ? 'انجام شده' : 'هنوز نه'],
        ['مدعی', `${d.claimant.business} (${d.claimant.owner}) — ${fa('ownership', d.claimant.account_status)}`],
        ['دارنده فعلی', `${d.existing.business} (${d.existing.owner}) — ${fa('ownership', d.existing.account_status)}`], ['پاسخ دارنده فعلی', d.existing_response]]} />
      <div className="actions"><Btn type="button" kind="secondary" onClick={() => setOpen(!open)}>{open ? 'بستن تاریخچه' : 'نمایش تاریخچه'}</Btn></div>
      {open && detail.data ? <ul className="timeline">{detail.data.history.map((h, i) => <li key={i}><Badge map="ownership" value={h.to_status} /> {h.reason} <span className="muted">{fmtDate(h.created_at)}</span></li>)}</ul> : null}
      {!d.claimant_proof_passed ? <Notice tone="warn">«مدعی برنده است» فقط پس از اثبات کنترل صفحه توسط مدعی ممکن است.</Notice> : null}
      <form onSubmit={(e) => { e.preventDefault(); act.run(); }}>
        <div className="row">
          <Field label="تصمیم"><Select options={[['EXISTING_WINS', 'دارنده فعلی ابقا شود'], ['CLAIMANT_WINS', 'مالکیت به مدعی داده شود']]} value={decision} onChange={(e) => setDecision(e.target.value)} /></Field>
          <Field label="دلیل (حداقل ۱۰ نویسه)"><input value={reason} onChange={(e) => setReason(e.target.value)} required minLength={10} /></Field>
        </div>
        <ErrorBox error={act.error} /><Btn type="submit" busy={act.busy}>ثبت تصمیم</Btn>
      </form>
    </Card>
  );
}

export default function StaffDisputes() {
  const { data, error, loading, reload } = useAsync(() => api.get('/staff/disputes'), []);
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  if (data.length === 0) return <Notice>اختلاف بازی وجود ندارد.</Notice>;
  return <>{data.map((d) => <Dispute key={d.id} d={d} reload={reload} />)}</>;
}
