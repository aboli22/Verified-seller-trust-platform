import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../auth.jsx';
import { Btn, Card, ErrorBox, Field, Notice, useAction } from '../../ui.jsx';

export default function Login() {
  const { requestOtp, verifyOtp } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [sent, setSent] = useState(false);
  const send = useAction(async () => { await requestOtp(phone); setSent(true); });
  const verify = useAction(async () => { await verifyOtp(phone, code); nav(loc.state?.from?.startsWith('/app') ? loc.state.from : '/app', { replace: true }); });
  const strong = verify.error && verify.error.code === 'STRONG_AUTH_REQUIRED';
  return (
    <Card title="ورود یا ثبت‌نام">
      {!sent ? (
        <form onSubmit={(e) => { e.preventDefault(); send.run(); }}>
          <Field label="شماره موبایل" hint="کد تأیید به این شماره پیامک می‌شود."><input className="mono" inputMode="tel" autoComplete="tel" placeholder="09123456789" value={phone} onChange={(e) => setPhone(e.target.value)} required /></Field>
          <ErrorBox error={send.error} /><Btn type="submit" busy={send.busy}>دریافت کد</Btn>
        </form>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); verify.run(); }}>
          <Notice>اگر شماره معتبر باشد، کد ۶ رقمی ارسال شده است (اعتبار ۲ دقیقه).</Notice>
          <Field label="کد تأیید"><input className="mono" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} required /></Field>
          <ErrorBox error={verify.error} />
          {strong ? <Notice tone="warn">این حساب کارمندی است. <Link to="/staff/login">ورود کارمندان</Link></Notice> : null}
          <div className="actions"><Btn type="submit" busy={verify.busy}>ورود</Btn><button type="button" className="btn secondary" onClick={() => { setSent(false); setCode(''); verify.reset(); }}>تغییر شماره / ارسال مجدد</button></div>
        </form>
      )}
    </Card>
  );
}
