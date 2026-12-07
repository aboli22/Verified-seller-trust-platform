import { Link, useParams } from 'react-router-dom';
import { api } from '../../api.js';
import { fa, fmtDate, safeUrl } from '../../labels.js';
import { Badge, Card, ErrorBox, KV, Loading, Notice, useAsync } from '../../ui.jsx';

const TRUST = { 1: 'پایه', 2: 'هویت تأییدشده', 3: 'هویت و صفحات تأییدشده' };
const STATUS_TONE = { ACTIVE: 'ok', SUSPENDED: 'warn', REVOKED: 'bad', EXPIRED: '' };

const internalPath = (url) => { try { return new URL(url).pathname; } catch { return null; } };

export default function Certificate() {
  const { identifier } = useParams();
  const { data, error, loading } = useAsync(() => api.get(`/activity-ids/${encodeURIComponent(identifier)}`, { auth: false }), [identifier]);
  if (loading) return <Loading />;
  if (error) {
    return error.status === 404 ? (
      <Notice tone="bad"><strong>این شناسه یافت نشد یا نامعتبر است.</strong><br />اگر این شناسه را در یک صفحه یا پیام دیده‌اید، احتمال جعل وجود دارد؛ آن را گزارش دهید.</Notice>
    ) : <ErrorBox error={error} />;
  }
  const d = data;
  return (
    <>
      <Card>
        <div className={`notice ${STATUS_TONE[d.status] || ''}`}>
          <Badge map="activity" value={d.status} /> {d.status_message}
        </div>
        <div className="big mono">{d.identifier}</div>
        <h2>{d.business_name}</h2>
        <KV items={[
          ['نوع فعالیت', fa('btype', d.business_type)], ['صاحب فعالیت', d.owner_display_name],
          ['تاریخ صدور', fmtDate(d.issued_at)], ['اعتبار تا', fmtDate(d.expires_at)], ['آخرین بررسی', fmtDate(d.last_reviewed_at)],
          ['سطح اعتماد', d.trust_level ? TRUST[d.trust_level] : null],
        ]} />
      </Card>

      {d.status === 'ACTIVE' ? (
        <Card title="صفحات تأییدشده">
          <Notice tone="warn">نام صفحه‌ای که در آن هستید باید دقیقاً با یکی از موارد زیر یکی باشد. در غیر این صورت آن صفحه جعلی است.</Notice>
          {d.verified_accounts.length === 0 ? <p className="muted">هنوز صفحه تأییدشده‌ای ثبت نشده است.</p> : (
            <ul>
              {d.verified_accounts.map((a) => {
                const url = safeUrl(a.url);
                const link = internalPath(a.account_link);
                return (
                  <li key={`${a.platform}${a.handle}`}>
                    <strong>{fa('platform', a.platform)}</strong>{' '}
                    {url ? <a className="mono" href={url} target="_blank" rel="noopener noreferrer nofollow">{a.handle}</a> : <span className="mono">{a.handle}</span>}
                    {link ? <> — <Link to={link}>لینک تأیید این صفحه</Link></> : null}
                  </li>
                );
              })}
            </ul>
          )}
          {d.contact && (d.contact.address || d.contact.phone) ? (
            <KV items={[['نشانی', d.contact.address], ['تلفن', d.contact.phone]]} />
          ) : null}
        </Card>
      ) : null}

      <Card title="کد QR گواهی">
        <img className="qr" src={`/api/v1/activity-ids/${encodeURIComponent(d.identifier)}/qr`} alt="کد QR این گواهی" />
      </Card>
      <Notice>{d.disclaimer}</Notice>
      <Link className="btn secondary" to={`/report?identifier=${encodeURIComponent(d.identifier)}`}>گزارش مشکل درباره این فعالیت</Link>
    </>
  );
}
