import { Navigate, Route, Routes } from 'react-router-dom';
import { PanelLayout, PublicLayout, RequireAuth } from './layouts.jsx';
import { Notice } from './ui.jsx';
import Home from './pages/public/Home.jsx';
import Certificate from './pages/public/Certificate.jsx';
import AccountLink from './pages/public/AccountLink.jsx';
import Report from './pages/public/Report.jsx';
import Track from './pages/public/Track.jsx';
import Help from './pages/public/Help.jsx';
import Login from './pages/auth/Login.jsx';
import StaffLogin from './pages/auth/StaffLogin.jsx';
import Dashboard from './pages/app/Dashboard.jsx';
import Identity from './pages/app/Identity.jsx';
import Businesses from './pages/app/Businesses.jsx';
import BusinessDetail from './pages/app/BusinessDetail.jsx';
import MyComplaints from './pages/app/MyComplaints.jsx';
import MyDisputes from './pages/app/MyDisputes.jsx';
import Notifications from './pages/app/Notifications.jsx';
import Verifications from './pages/staff/Verifications.jsx';
import VerificationDetail from './pages/staff/VerificationDetail.jsx';
import ChannelChecks from './pages/staff/ChannelChecks.jsx';
import StaffDisputes from './pages/staff/StaffDisputes.jsx';
import StaffComplaints from './pages/staff/StaffComplaints.jsx';
import ComplaintDetail from './pages/staff/ComplaintDetail.jsx';
import Appeals from './pages/staff/Appeals.jsx';
import ActivityAdmin from './pages/staff/ActivityAdmin.jsx';
import Reports from './pages/admin/Reports.jsx';
import Audit from './pages/admin/Audit.jsx';
import Users from './pages/admin/Users.jsx';
import Clients from './pages/admin/Clients.jsx';

const ID = ['ID_REVIEWER'];
const CASE = ['CASE_REVIEWER', 'ADMIN'];
const READ = ['ADMIN', 'AUDITOR'];
const ADMIN = ['ADMIN'];
const guard = (roles, el) => <RequireAuth roles={roles}>{el}</RequireAuth>;

export default function App() {
  return (
    <Routes>
      <Route element={<PublicLayout />}>
        <Route index element={<Home />} />
        <Route path="v/:identifier" element={<Certificate />} />
        <Route path="a/:token" element={<AccountLink />} />
        <Route path="report" element={<Report />} />
        <Route path="track" element={<Track />} />
        <Route path="help" element={<Help />} />
        <Route path="login" element={<Login />} />
        <Route path="staff/login" element={<StaffLogin />} />
      </Route>

      <Route path="app" element={<RequireAuth><PanelLayout kind="user" /></RequireAuth>}>
        <Route index element={<Dashboard />} />
        <Route path="identity" element={<Identity />} />
        <Route path="businesses" element={<Businesses />} />
        <Route path="businesses/:id" element={<BusinessDetail />} />
        <Route path="complaints" element={<MyComplaints />} />
        <Route path="disputes" element={<MyDisputes />} />
        <Route path="notifications" element={<Notifications />} />
      </Route>

      <Route path="staff" element={<RequireAuth roles={['ID_REVIEWER', 'CASE_REVIEWER', 'ADMIN']}><PanelLayout kind="staff" /></RequireAuth>}>
        <Route index element={<Notice>از منوی بالا بخش مورد نظر را انتخاب کنید.</Notice>} />
        <Route path="verifications" element={guard(ID, <Verifications />)} />
        <Route path="verifications/:id" element={guard(ID, <VerificationDetail />)} />
        <Route path="channel-checks" element={guard(ID, <ChannelChecks />)} />
        <Route path="disputes" element={guard(ID, <StaffDisputes />)} />
        <Route path="complaints" element={guard(CASE, <StaffComplaints />)} />
        <Route path="complaints/:id" element={guard(CASE, <ComplaintDetail />)} />
        <Route path="appeals" element={guard(CASE, <Appeals />)} />
        <Route path="activity" element={guard(CASE, <ActivityAdmin />)} />
      </Route>

      <Route path="admin" element={<RequireAuth roles={READ}><PanelLayout kind="admin" /></RequireAuth>}>
        <Route index element={<Navigate to="reports" replace />} />
        <Route path="reports" element={<Reports />} />
        <Route path="audit" element={<Audit />} />
        <Route path="users" element={guard(ADMIN, <Users />)} />
        <Route path="clients" element={guard(ADMIN, <Clients />)} />
      </Route>

      <Route path="*" element={<div className="container"><Notice>صفحه‌ای که دنبال آن هستید پیدا نشد.</Notice></div>} />
    </Routes>
  );
}
