import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, qs } from '../../api.js';
import { L, fa, fmtDate } from '../../labels.js';
import { Badge, Card, ErrorBox, Field, Loading, Pager, Select, Table, optionsOf, useAsync } from '../../ui.jsx';

export default function Verifications() {
  const [status, setStatus] = useState('PENDING_VERIFICATION');
  const [page, setPage] = useState(1);
  const { data, error, loading } = useAsync(() => api.get(`/staff/verifications${qs({ status, page })}`), [status, page]);
  return (
    <Card title="صف درخواست‌های احراز هویت">
      <Field label="وضعیت"><Select options={optionsOf(L.verification, ['PENDING_VERIFICATION', 'NEEDS_MORE_INFO', 'VERIFIED', 'REJECTED'])} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} /></Field>
      {loading ? <Loading /> : error ? <ErrorBox error={error} /> : (
        <>
          <Table cols={[
            { title: 'ثبت', render: (r) => fmtDate(r.submitted_at) }, { title: 'نوع', render: (r) => fa('person', r.person_type) },
            { title: 'نام نمایشی', render: (r) => r.display_name }, { title: 'وضعیت', render: (r) => <Badge map="verification" value={r.status} /> },
            { title: 'ارجاع', render: (r) => (r.assigned_to_me ? 'به شما' : 'بدون ارجاع') },
            { title: '', render: (r) => <Link to={`/staff/verifications/${r.id}`}>بررسی</Link> },
          ]} rows={data.results} empty="درخواستی در این وضعیت نیست." />
          <Pager page={page} setPage={setPage} hasNext={data.results.length >= 20} />
        </>
      )}
    </Card>
  );
}
