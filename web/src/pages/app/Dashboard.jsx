import { Link } from 'react-router-dom';
import { api } from '../../api.js';
import { fa } from '../../labels.js';
import {
  Badge,
  Card,
  EmptyState,
  ErrorBox,
  Loading,
  Notice,
  PageHeader,
  StatCard,
  Stepper,
  useAsync,
} from '../../ui.jsx';

const optional = (error) => {
  if ([400, 404].includes(error.status)) return null;
  return Promise.reject(error);
};

async function loadDashboard() {
  const [person, businessesResult] = await Promise.all([
    api.get('/persons/me').catch(optional),
    api.get('/businesses'),
  ]);

  const businesses = Array.isArray(businessesResult)
    ? businessesResult
    : businessesResult?.results || [];

  const identityVerified = person?.verification_status === 'VERIFIED';
  const firstBusiness = businesses[0] || null;

  let activity = null;

  if (identityVerified && firstBusiness) {
    activity = await api.get(`/businesses/${firstBusiness.id}/activity-id`).catch(optional);
  }

  return { person, businesses, firstBusiness, activity };
}

function getActivityDone(activity) {
  if (!activity) return false;
  return Boolean(activity.identifier || activity.activity_identifier || activity.id);
}

function getActivityIdentifier(activity) {
  if (!activity) return null;
  return activity.identifier || activity.activity_identifier || null;
}

export default function Dashboard() {
  const dashboard = useAsync(loadDashboard, []);

  if (dashboard.loading) {
    return <Loading label="در حال آماده‌سازی داشبورد…" />;
  }

  if (dashboard.error) {
    return <ErrorBox error={dashboard.error} />;
  }

  const { person, businesses, firstBusiness, activity } = dashboard.data;

  const profileDone = Boolean(person);
  const identityVerified = person?.verification_status === 'VERIFIED';
  const businessDone = businesses.length > 0;
  const activityDone = getActivityDone(activity);
  const activityIdentifier = getActivityIdentifier(activity);

  const rawSteps = [
    {
      label: 'تکمیل پروفایل و اطلاعات هویتی',
      done: profileDone,
      to: '/app/identity',
      description: profileDone
        ? 'اطلاعات پایه هویتی شما در سامانه ثبت شده است.'
        : 'اطلاعات شخصی و هویتی لازم برای شروع بررسی را ثبت کنید.',
    },
    {
      label: 'تأیید هویت توسط کارشناس',
      done: identityVerified,
      to: '/app/identity',
      description: identityVerified
        ? 'هویت شما بررسی و تأیید شده است.'
        : 'مدارک را ارسال کنید و نتیجه بررسی کارشناس را پیگیری کنید.',
    },
    {
      label: 'ثبت کسب‌وکار',
      done: businessDone,
      to: '/app/businesses',
      description: businessDone
        ? `${businesses.length} کسب‌وکار در حساب شما ثبت شده است.`
        : 'نام، نوع فعالیت و اطلاعات کسب‌وکار خود را ثبت کنید.',
    },
    {
      label: 'تأیید صفحه‌ها و دریافت شناسه فعالیت',
      done: activityDone,
      to: firstBusiness ? `/app/businesses/${firstBusiness.id}` : '/app/businesses',
      description: activityDone
        ? 'شناسه فعالیت برای کسب‌وکار شما صادر شده است.'
        : 'مالکیت صفحه یا وب‌سایت را اثبات کنید و درخواست صدور شناسه بدهید.',
    },
  ];

  const currentIndex = rawSteps.findIndex((step) => !step.done);

  const steps = rawSteps.map((step, index) => ({
    ...step,
    current: index === currentIndex,
    action: index === currentIndex ? (
      <Link className="btn" to={step.to}>
        {index === 0
          ? 'تکمیل اطلاعات'
          : index === 1
            ? 'پیگیری احراز هویت'
            : index === 2
              ? 'ثبت کسب‌وکار'
              : 'مدیریت صفحه‌ها و شناسه'}
      </Link>
    ) : null,
  }));

  const progress = rawSteps.filter((step) => step.done).length;
  const completed = progress === rawSteps.length;

  return (
    <>
      <PageHeader
        eyebrow="داشبورد کاربری"
        title={person?.display_name ? `سلام، ${person.display_name}` : 'برای دریافت شناسه فعالیت آماده شوید'}
        description={
          completed
            ? 'مراحل اصلی حساب شما تکمیل شده است. وضعیت کسب‌وکار و شناسه خود را از همین پنل مدیریت کنید.'
            : `از ۴ مرحله اصلی، ${progress} مرحله را تکمیل کرده‌اید. قدم بعدی در پایین مشخص شده است.`
        }
        actions={
          firstBusiness ? (
            <Link className="btn secondary" to={`/app/businesses/${firstBusiness.id}`}>
              مدیریت کسب‌وکار
            </Link>
          ) : (
            <Link className="btn secondary" to="/app/identity">
              مشاهده پرونده هویتی
            </Link>
          )
        }
      />

      <div className="stats-grid">
        <StatCard
          label="وضعیت احراز هویت"
          value={person ? fa('verification', person.verification_status) : 'تکمیل‌نشده'}
          hint={identityVerified ? 'امکان ثبت و مدیریت کسب‌وکار فعال است.' : 'برای صدور شناسه، تأیید هویت الزامی است.'}
          tone={identityVerified ? 'ok' : 'warn'}
          icon="◎"
        />

        <StatCard
          label="کسب‌وکارهای ثبت‌شده"
          value={businesses.length.toLocaleString('fa-IR')}
          hint={businessDone ? 'برای مشاهده جزئیات، وارد بخش کسب‌وکارها شوید.' : 'هنوز کسب‌وکاری در این حساب ثبت نشده است.'}
          tone={businessDone ? 'ok' : ''}
          icon="▣"
        />

        <StatCard
          label="شناسه فعالیت"
          value={activityIdentifier || 'صادر نشده'}
          hint={
            activity?.status
              ? `وضعیت فعلی: ${fa('activity', activity.status)}`
              : 'پس از تأیید مالکیت صفحه امکان صدور فراهم می‌شود.'
          }
          tone={activity?.status === 'ACTIVE' ? 'ok' : activity ? 'warn' : ''}
          icon="✓"
        />
      </div>

      <div className="dashboard-grid">
        <Card title="مسیر دریافت شناسه فعالیت" className="dashboard-steps-card">
          <Stepper steps={steps} />
        </Card>

        <aside className="dashboard-side">
          <Card title="خلاصه وضعیت">
            <div className="account-summary">
              <div className="account-summary-row">
                <span>پروفایل هویتی</span>
                {person ? (
                  <Badge map="verification" value={person.verification_status} />
                ) : (
                  <span className="badge warn">تکمیل‌نشده</span>
                )}
              </div>

              <div className="account-summary-row">
                <span>تعداد کسب‌وکارها</span>
                <strong>{businesses.length.toLocaleString('fa-IR')}</strong>
              </div>

              <div className="account-summary-row">
                <span>شناسه فعالیت</span>
                {activity?.status ? (
                  <Badge map="activity" value={activity.status} />
                ) : (
                  <span className="badge">صادر نشده</span>
                )}
              </div>
            </div>

            {activityIdentifier ? (
              <div className="activity-summary">
                <span>شناسه شما</span>
                <strong className="mono">{activityIdentifier}</strong>

                <Link className="btn secondary" to={`/v/${encodeURIComponent(activityIdentifier)}`}>
                  مشاهده گواهی عمومی
                </Link>
              </div>
            ) : null}
          </Card>

          <Card title="دسترسی سریع">
            <div className="quick-links">
              <Link to="/app/identity">
                <span aria-hidden="true">◎</span>
                <div>
                  <strong>هویت و مدارک</strong>
                  <small>مشاهده وضعیت بررسی</small>
                </div>
              </Link>

              <Link to="/app/businesses">
                <span aria-hidden="true">▣</span>
                <div>
                  <strong>کسب‌وکارها</strong>
                  <small>صفحه‌ها و شناسه فعالیت</small>
                </div>
              </Link>

              <Link to="/app/complaints">
                <span aria-hidden="true">◫</span>
                <div>
                  <strong>شکایت‌های من</strong>
                  <small>ثبت و پیگیری پرونده‌ها</small>
                </div>
              </Link>

              <Link to="/app/notifications">
                <span aria-hidden="true">◉</span>
                <div>
                  <strong>اعلان‌ها</strong>
                  <small>پیام‌های جدید سامانه</small>
                </div>
              </Link>
            </div>
          </Card>
        </aside>
      </div>

      {!businessDone && identityVerified ? (
        <EmptyState
          title="اکنون می‌توانید کسب‌وکار خود را ثبت کنید"
          description="هویت شما تأیید شده است. با ثبت کسب‌وکار، فرایند تأیید صفحه‌ها و دریافت شناسه فعالیت را شروع کنید."
          icon="▣"
          action={<Link className="btn" to="/app/businesses">ثبت اولین کسب‌وکار</Link>}
        />
      ) : null}

      <Notice tone="warn" className="dashboard-notice">
        ثبت حساب یا کسب‌وکار به‌تنهایی به معنی تأیید آن نیست. شناسه فعالیت
        فقط پس از تأیید هویت و مالکیت صفحه صادر می‌شود.
      </Notice>
    </>
  );
}