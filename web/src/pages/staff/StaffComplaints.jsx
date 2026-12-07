import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, qs } from '../../api.js';
import { L, fa, fmtDate } from '../../labels.js';
import { Badge, Card, ErrorBox, Field, Loading, Pager, Select, Table, optionsOf, useAsync } from '../../ui.jsx';

export default function StaffComplaints() {
  const [status, setStatus] = useState('SUBMITTED');
  const [page, setPage] = useState(1);
  const { data, error, loading } = useAsync(() => api.get(`/staff/complaints${qs({ status, page })}`), [status, page]);
  return (
    <Card title="صف شکایت‌ها">
      <Field label="وضعیت"><Select options={optionsOf(L.complaint)} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} /></Field>
      {loading ? <Loading /> : error ? <ErrorBox error={error} /> : (
        <>
          <Table cols={[
            { title: 'شماره', render: (c) => <span className="mono">{c.reference_number}</span> }, { title: 'موضوع', render: (c) => fa('category', c.category) },
            { title: 'اولویت', render: (c) => (c.priority === 'HIGH' ? <span className="badge bad">بالا</span> : 'عادی') },
            { title: 'وضعیت', render: (c) => <Badge map="complaint" value={c.status} /> }, { title: 'ثبت', render: (c) => fmtDate(c.created_at) },
            { title: 'ارجاع', render: (c) => (c.assigned_to_me ? 'به شما' : 'بدون ارجاع') },
            { title: '', render: (c) => <Link to={`/staff/complaints/${c.id}`}>رسیدگی</Link> },
          ]} rows={data.results} empty="پرونده‌ای در این وضعیت نیست." />
          <Pager page={page} setPage={setPage} hasNext={data.results.length >= 20} />
        </>
      )}
    </Card>
  );
}
