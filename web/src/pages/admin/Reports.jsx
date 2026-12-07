import { api } from '../../api.js';
import { fmtDate } from '../../labels.js';
import { Card, ErrorBox, Loading, Notice, Tree, useAsync } from '../../ui.jsx';

const TITLES = {
  persons_by_verification_status: 'اشخاص بر اساس وضعیت احراز', verification_requests: 'درخواست‌های احراز هویت', businesses: 'کسب‌وکارها',
  digital_accounts_by_status: 'حساب‌های دیجیتال بر اساس وضعیت', activity_ids: 'شناسه‌های فعالیت', complaints: 'شکایت‌ها', api_clients: 'سامانه‌های همکار',
};

export default function Reports() {
  const { data, error, loading } = useAsync(() => api.get('/admin/reports/summary'), []);
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  const { generated_at: at, users_total: users, ownership_disputes_open: disputes, appeals_open: appeals, ...rest } = data;
  return (
    <>
      <Notice>گزارش‌ها فقط آمار تجمیعی‌اند و داده شخصی ندارند. زمان تهیه: {fmtDate(at)}</Notice>
      <Card title="شمارنده‌های کلی">
        <dl className="kv"><dt>کاربران ثبت‌نام‌شده</dt><dd>{users}</dd><dt>اختلاف مالکیت باز</dt><dd>{disputes}</dd><dt>اعتراض باز</dt><dd>{appeals}</dd></dl>
      </Card>
      {Object.entries(rest).map(([k, v]) => <Card key={k} title={TITLES[k] || k}><Tree data={v} /></Card>)}
    </>
  );
}
