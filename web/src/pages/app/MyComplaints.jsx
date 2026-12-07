import { Link } from 'react-router-dom';
import { api } from '../../api.js';
import { fa, fmtDate } from '../../labels.js';
import { Badge, Card, ErrorBox, Loading, Table, useAsync } from '../../ui.jsx';

export default function MyComplaints() {
  const { data, error, loading } = useAsync(() => api.get('/complaints/mine'), []);
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  return (
    <Card title="شکایت‌های من و شکایت‌های مرتبط با فعالیت من">
      <Table cols={[
        { title: 'شماره پیگیری', render: (c) => <Link className="mono" to={`/track?ref=${c.reference_number}`}>{c.reference_number}</Link> },
        { title: 'موضوع', render: (c) => fa('category', c.category) },
        { title: 'نقش من', render: (c) => (c.my_role === 'REPORTER' ? 'گزارش‌دهنده' : 'طرف گزارش‌شده') },
        { title: 'وضعیت', render: (c) => <Badge map="complaint" value={c.status} /> },
        { title: 'ثبت', render: (c) => fmtDate(c.created_at) },
      ]} rows={data} empty="شکایتی ثبت نشده است." />
    </Card>
  );
}
