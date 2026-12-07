import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

const TrustItem = ({ number, title, children }) => (
  <article className="trust-item">
    <span className="trust-item-number" aria-hidden="true">{number}</span>
    <div>
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  </article>
);

export default function Home() {
  const [identifier, setIdentifier] = useState('');
  const navigate = useNavigate();

  const lookup = (event) => {
    event.preventDefault();

    const value = identifier.trim();
    if (!value) return;

    navigate(`/v/${encodeURIComponent(value)}`);
  };

  return (
    <>
      <section className="home-hero" aria-labelledby="hero-title">
        <div className="home-hero-copy">
          <span className="eyebrow">استعلام عمومی و رایگان</span>

          <h1 id="hero-title">پیش از پرداخت، اصالت صفحه فروشنده را بررسی کنید</h1>

          <p className="lead">
            شناسه فعالیت را وارد کنید و مطمئن شوید صفحه‌ای که در آن هستید
            در فهرست صفحات تأییدشده همان کسب‌وکار قرار دارد.
          </p>

          <form className="lookup lookup-card" onSubmit={lookup} role="search">
            <div className="lookup-field">
              <label htmlFor="activity-identifier">شناسه فعالیت</label>

              <input
                id="activity-identifier"
                className="mono"
                value={identifier}
                onChange={(event) => setIdentifier(event.target.value)}
                placeholder="ACT-XXXXXXXXXX-X"
                autoComplete="off"
                spellCheck="false"
              />
            </div>

            <button className="btn lookup-button" type="submit" disabled={!identifier.trim()}>
              استعلام شناسه
            </button>
          </form>

          <p className="lookup-hint">
            شناسه را دقیقاً مطابق گواهی یا بیوی فروشنده وارد کنید. اگر گواهی
            دارای کد QR است، می‌توانید آن را اسکن کنید.
          </p>

          <div className="hero-actions">
            <Link className="btn secondary" to="/help">راهنمای تشخیص صفحه معتبر</Link>
            <Link className="text-link" to="/report">گزارش صفحه مشکوک</Link>
          </div>
        </div>

        <aside className="certificate-preview" aria-label="نمونه گواهی">
          <div className="certificate-preview-head">
            <div>
              <span className="certificate-label">نمونه گواهی عمومی</span>
              <strong>وضعیت شناسه فعالیت</strong>
            </div>

            <span className="badge ok">فعال</span>
          </div>

          <div className="certificate-business">
            <span className="certificate-logo" aria-hidden="true">✓</span>

            <div>
              <h2>نام کسب‌وکار</h2>
              <p>هویت و مالکیت صفحه تأییدشده</p>
            </div>
          </div>

          <div className="certificate-code mono">ACT-••••••••••-•</div>

          <dl className="certificate-details">
            <div>
              <dt>سطح اعتماد</dt>
              <dd>هویت و صفحات تأییدشده</dd>
            </div>

            <div>
              <dt>نوع فعالیت</dt>
              <dd>فروشگاه یا ارائه‌دهنده خدمت</dd>
            </div>
          </dl>

          <div className="verified-page">
            <span className="verified-page-icon" aria-hidden="true">✓</span>

            <div>
              <strong>صفحه تأییدشده</strong>
              <span className="mono">@verified_page</span>
            </div>
          </div>

          <p className="certificate-warning">
            نام کاربری صفحه باید دقیقاً با مورد نمایش‌داده‌شده در گواهی
            یکسان باشد.
          </p>
        </aside>
      </section>

      <section className="trust-section" aria-labelledby="trust-title">
        <div className="section-heading">
          <span className="eyebrow">بررسی سه‌مرحله‌ای</span>
          <h2 id="trust-title">داشتن یک تصویر گواهی به‌تنهایی کافی نیست</h2>
          <p>
            گواهی را فقط از مسیر رسمی باز کنید و این سه مورد را با صفحه
            فروشنده تطبیق دهید.
          </p>
        </div>

        <div className="trust-grid">
          <TrustItem number="۱" title="وضعیت شناسه">
            وضعیت شناسه باید فعال باشد. شناسه تعلیق‌شده، منقضی یا لغوشده
            برای اعتماد به معامله کافی نیست.
          </TrustItem>

          <TrustItem number="۲" title="نام و نوع فعالیت">
            نام کسب‌وکار و نوع فعالیت نمایش‌داده‌شده را با کالا یا خدمتی
            که می‌خواهید بخرید مقایسه کنید.
          </TrustItem>

          <TrustItem number="۳" title="نام دقیق صفحه">
            نام کاربری صفحه فعلی باید دقیقاً در فهرست صفحات تأییدشده گواهی
            وجود داشته باشد.
          </TrustItem>
        </div>
      </section>

      <section className="audience-section">
        <article className="audience-card buyer-card">
          <span className="audience-icon" aria-hidden="true">◉</span>

          <div>
            <span className="eyebrow">برای خریداران</span>
            <h2>قبل و بعد از معامله مسیر مشخصی دارید</h2>

            <ol className="numbered-list">
              <li>شناسه یا QR گواهی را استعلام کنید.</li>
              <li>نام صفحه را با صفحات تأییدشده مقایسه کنید.</li>
              <li>در صورت بروز مشکل، شکایت را با مستندات ثبت کنید.</li>
              <li>وضعیت رسیدگی را با شماره پیگیری ببینید.</li>
            </ol>

            <div className="actions">
              <Link className="btn" to="/report">ثبت شکایت یا گزارش</Link>
              <Link className="btn secondary" to="/track">پیگیری شکایت</Link>
            </div>
          </div>
        </article>

        <article className="audience-card seller-card">
          <span className="audience-icon" aria-hidden="true">✓</span>

          <div>
            <span className="eyebrow">برای صاحبان فعالیت</span>
            <h2>اصالت صفحه خود را برای مخاطب قابل بررسی کنید</h2>

            <p>
              پس از تأیید هویت، کسب‌وکار خود را ثبت کنید، مالکیت صفحه‌ها
              را اثبات کنید و شناسه فعالیت بگیرید.
            </p>

            <ul className="check-list">
              <li>احراز هویت مالک یا نماینده</li>
              <li>تأیید مالکیت صفحه یا وب‌سایت</li>
              <li>گواهی عمومی همراه با QR</li>
              <li>لینک اختصاصی تأیید هر صفحه</li>
            </ul>

            <div className="actions">
              <Link className="btn" to="/login">شروع ثبت‌نام و احراز هویت</Link>
            </div>
          </div>
        </article>
      </section>

      <section className="home-disclaimer">
        <div className="home-disclaimer-icon" aria-hidden="true">i</div>

        <div>
          <strong>دامنه تأیید سامانه را درست تفسیر کنید</strong>
          <p>
            تأیید هویت و مالکیت صفحه به معنی تضمین کیفیت کالا، انجام
            معامله، بازگشت وجه یا صحت همه ادعاهای تبلیغاتی نیست.
          </p>
        </div>

        <Link to="/help">مطالعه راهنمای کامل</Link>
      </section>
    </>
  );
}