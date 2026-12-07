import { useEffect, useState } from 'react';
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { api } from './api.js';
import { useAuth } from './auth.jsx';
import { Loading, Notice } from './ui.jsx';

const ID = ['ID_REVIEWER'];
const CASE = ['CASE_REVIEWER', 'ADMIN'];
const READ = ['ADMIN', 'AUDITOR'];
const ADMIN = ['ADMIN'];

const NAV = {
  user: [
    ['/app', 'داشبورد', null, true, '⌂'],
    ['/app/identity', 'هویت و مدارک', null, false, '◎'],
    ['/app/businesses', 'کسب‌وکارها', null, false, '▣'],
    ['/app/complaints', 'شکایت‌های من', null, false, '◫'],
    ['/app/disputes', 'اختلاف‌های مالکیت', null, false, '◇'],
  ],
  staff: [
    ['/staff/verifications', 'احراز هویت', ID, false, '◎'],
    ['/staff/channel-checks', 'بررسی صفحات', ID, false, '▤'],
    ['/staff/disputes', 'اختلاف مالکیت', ID, false, '◇'],
    ['/staff/complaints', 'رسیدگی به شکایت‌ها', CASE, false, '◫'],
    ['/staff/appeals', 'اعتراض‌ها', CASE, false, '↺'],
    ['/staff/activity', 'مدیریت شناسه‌ها', CASE, false, '▣'],
  ],
  admin: [
    ['/admin/reports', 'گزارش‌ها', READ, false, '▥'],
    ['/admin/audit', 'ممیزی سامانه', READ, false, '⌁'],
    ['/admin/users', 'مدیریت کاربران', ADMIN, false, '♙'],
    ['/admin/clients', 'سامانه‌های همکار', ADMIN, false, '⌘'],
  ],
};

const PANEL_LABELS = {
  user: { title: 'پنل کاربری', description: 'مدیریت هویت، کسب‌وکار و شناسه فعالیت' },
  staff: { title: 'پنل کارشناسی', description: 'بررسی پرونده‌ها و درخواست‌های ارجاع‌شده' },
  admin: { title: 'مدیریت سامانه', description: 'گزارش، ممیزی و کنترل دسترسی‌ها' },
};

export function RequireAuth({ roles, children }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <main className="container auth-loading">
        <Loading label="در حال بررسی نشست کاربری…" />
      </main>
    );
  }

  if (!user) {
    return <Navigate to={roles ? '/staff/login' : '/login'} state={{ from: location.pathname }} replace />;
  }

  if (roles && !roles.some((role) => user.roles.includes(role))) {
    return (
      <main className="container">
        <Notice tone="bad">
          <strong>دسترسی غیرمجاز</strong>
          <p>نقش کاربری شما اجازه مشاهده این بخش را نمی‌دهد.</p>
        </Notice>
      </main>
    );
  }

  return children;
}

const Mark = () => (
  <svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true" focusable="false">
    <circle cx="15" cy="15" r="15" fill="var(--primary)" />
    <path
      d="M8.5 15.5l4.2 4.2 8.8-10"
      fill="none"
      stroke="var(--primary-text)"
      strokeWidth="2.6"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
);

const SkipLink = () => (<a className="skip-link" href="#main">پرش به محتوای اصلی</a>);

function PublicTopBar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const items = [
    ['/', 'استعلام', true],
    ['/report', 'ثبت شکایت'],
    ['/track', 'پیگیری شکایت'],
    ['/help', 'راهنما'],
  ];

  const exit = async () => {
    await logout();
    navigate('/');
  };

  const staffRoles = ['ID_REVIEWER', 'CASE_REVIEWER', 'ADMIN', 'AUDITOR'];

  return (
    <header className="topbar public-topbar">
      <div className="container">
        <Link className="brand" to="/">
          <Mark />
          <span>
            <strong>سامانه شناسه و اعتماد</strong>
            <small>فعالیت دیجیتال</small>
          </span>
        </Link>

        <nav className="nav" aria-label="منوی اصلی">
          {items.map(([to, text, end]) => (
            <NavLink key={to} to={to} end={!!end}>{text}</NavLink>
          ))}
        </nav>

        {user ? (
          <div className="topbar-actions">
            <Link
              className="btn secondary"
              to={user.roles?.some((role) => staffRoles.includes(role)) ? '/staff' : '/app'}
            >
              ورود به پنل
            </Link>
            <button type="button" className="btn text-button" onClick={exit}>خروج</button>
          </div>
        ) : (
          <Link className="btn secondary" to="/login">ورود / ثبت‌نام</Link>
        )}
      </div>
    </header>
  );
}

function PanelTopBar({ kind, onMenu }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const panel = PANEL_LABELS[kind];

  const exit = async () => {
    await logout();
    navigate('/');
  };

  return (
    <header className="panel-topbar">
      <button type="button" className="panel-menu-button" aria-label="بازکردن منوی پنل" onClick={onMenu}>
        ☰
      </button>

      <Link className="brand compact-brand" to="/">
        <Mark />
        <span>شناسه و اعتماد</span>
      </Link>

      <div className="panel-topbar-title">
        <strong>{panel.title}</strong>
        <span>{panel.description}</span>
      </div>

      <div className="panel-account">
        <div className="panel-account-copy">
          <strong>{user?.display_name || user?.email || user?.phone || 'کاربر سامانه'}</strong>
          {user?.email ? <span>{user.email}</span> : null}
        </div>
        <button type="button" className="btn secondary panel-logout" onClick={exit}>خروج</button>
      </div>
    </header>
  );
}

function PanelSidebar({ kind, items, open, onClose }) {
  const panel = PANEL_LABELS[kind];

  return (
    <>
      {open ? (
        <button type="button" className="sidebar-backdrop" aria-label="بستن منو" onClick={onClose} />
      ) : null}

      <aside className={`panel-sidebar ${open ? 'open' : ''}`}>
        <div className="sidebar-heading">
          <span className="sidebar-heading-icon">
            {kind === 'user' ? 'ش' : kind === 'staff' ? 'ک' : 'م'}
          </span>
          <div>
            <strong>{panel.title}</strong>
            <span>{panel.description}</span>
          </div>
          <button type="button" className="sidebar-close" aria-label="بستن منو" onClick={onClose}>×</button>
        </div>

        <nav className="sidebar-nav" aria-label="منوی پنل">
          {items.map(([to, text, , end, icon, badge]) => (
            <NavLink key={to} to={to} end={!!end} onClick={onClose}>
              <span className="sidebar-nav-icon" aria-hidden="true">{icon}</span>
              <span>{text}</span>
              {badge ? (
                <span className="count" aria-label={`${badge} اعلان خوانده‌نشده`}>{badge}</span>
              ) : null}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <Link to="/" onClick={onClose}>بازگشت به صفحه عمومی</Link>
        </div>
      </aside>
    </>
  );
}

export function PublicLayout() {
  return (
    <div className="public-layout">
      <SkipLink />
      <PublicTopBar />

      <main id="main" tabIndex={-1} className="container">
        <Outlet />
      </main>

      <footer className="site-footer">
        <div className="container footer-grid">
          <div>
            <strong>سامانه شناسه و اعتماد فعالیت دیجیتال</strong>
            <p>تأیید هویت یا مالکیت صفحه، تضمین معامله یا کیفیت کالا و خدمت نیست.</p>
          </div>
          <div className="footer-links">
            <Link to="/help">راهنما</Link>
            <Link to="/report">ثبت شکایت</Link>
            <Link to="/track">پیگیری شکایت</Link>
            <Link to="/staff/login">ورود کارمندان</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}

export function PanelLayout({ kind }) {
  const { hasRole } = useAuth();
  const [unread, setUnread] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();

  useEffect(() => { setMenuOpen(false); }, [location.pathname]);

  useEffect(() => {
    if (kind !== 'user') return undefined;

    let live = true;

    const load = () => {
      api.get('/notifications/unread-count').then(
        (result) => { if (live) setUnread(result.unread || 0); },
        () => {},
      );
    };

    load();
    const timer = window.setInterval(load, 60000);

    return () => { live = false; window.clearInterval(timer); };
  }, [kind]);

  const items = NAV[kind]
    .filter(([, , roles]) => !roles || hasRole(...roles))
    .map((item) => [...item]);

  if (kind === 'user') {
    items.push(['/app/notifications', 'اعلان‌ها', null, false, '◉', unread || null]);
  }

  return (
    <div className="panel-layout">
      <SkipLink />
      <PanelTopBar kind={kind} onMenu={() => setMenuOpen(true)} />
      <PanelSidebar kind={kind} items={items} open={menuOpen} onClose={() => setMenuOpen(false)} />

      <main id="main" tabIndex={-1} className="panel-main">
        <Outlet />
      </main>
    </div>
  );
}