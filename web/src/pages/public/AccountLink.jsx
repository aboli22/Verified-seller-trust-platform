import { Link, useParams } from 'react-router-dom';
import { api } from '../../api.js';
import { fa, fmtDate, safeUrl } from '../../labels.js';
import { Card, ErrorBox, KV, Loading, Notice, useAsync } from '../../ui.jsx';

export default function AccountLink() {
  const { token } = useParams();
  const { data, error, loading } = useAsync(() => api.get(`/account-links/${encodeURIComponent(token)}`, { auth: false }), [token]);
  if (loading) return <Loading />;
  if (error) {
    return error.status === 404 ? (
      <Notice tone="bad"><strong>این لینک معتبر نیست یا تأیید این صفحه منقضی/لغو شده است.</strong><br />اگر این لینک را در بیو یک صفحه دیده‌اید، به آن صفحه اعتماد نکنید.</Notice>
    ) : <ErrorBox error={error} />;
  }
  const url = safeUrl(data.url);
  return (
    <>
      <Card title="این گواهی فقط برای صفحه زیر معتبر است">
        <div className="big">{fa('platform', data.platform)}: {data.handle}</div>
        <Notice tone="warn">{data.notice}</Notice>
        <KV items={[['فعالیت', data.business_name], ['تأیید مالکیت صفحه', fmtDate(data.verified_at)]]} />
        {url ? <p><a href={url} target="_blank" rel="noopener noreferrer nofollow">رفتن به صفحه</a></p> : null}
        <Link className="btn" to={`/v/${encodeURIComponent(data.identifier)}`}>مشاهده گواهی کامل</Link>
      </Card>
      <Notice>{data.disclaimer}</Notice>
    </>
  );
}
