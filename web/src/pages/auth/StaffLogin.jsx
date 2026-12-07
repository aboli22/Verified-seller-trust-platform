import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../auth.jsx';
import { Btn, Card, ErrorBox, Field, Notice, useAction } from '../../ui.jsx';

export default function StaffLogin() {
  const { staffLogin, staffMfa } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [token, setToken] = useState('');
  const [code, setCode] = useState('');
  const step1 = useAction(async () => { const r = await staffLogin(email, password); setToken(r.mfa_token); setPassword(''); });
  const step2 = useAction(async () => {
    const u = await staffMfa(token, code);
    nav(u.roles.some((r) => ['ID_REVIEWER', 'CASE_REVIEWER'].includes(r)) ? '/staff' : '/admin', { replace: true });
  });
  return (
    <Card title="ورود کارمندان">
      {!token ? (
        <form onSubmit={(e) => { e.preventDefault(); step1.run(); }}>
          <Field label="ایمیل سازمانی"><input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required /></Field>
          <Field label="رمز عبور"><input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></Field>
          <ErrorBox error={step1.error} /><Btn type="submit" busy={step1.busy}>ادامه</Btn>
        </form>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); step2.run(); }}>
          <Notice>کد ۶ رقمی برنامه Authenticator را وارد کنید.</Notice>
          <Field label="کد تأیید دومرحله‌ای"><input className="mono" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} required /></Field>
          <ErrorBox error={step2.error} /><Btn type="submit" busy={step2.busy}>ورود</Btn>
        </form>
      )}
    </Card>
  );
}
