import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, uploadFiles } from '../../api.js';
import { solveChallenge } from '../../captcha.js';
import { useAuth } from '../../auth.jsx';
import { L } from '../../labels.js';
import { Btn, Card, ErrorBox, Field, Notice, Select, optionsOf, useAction, useFields } from '../../ui.jsx';

export default function Report() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const [mode, setMode] = useState(params.get('identifier') ? 'identifier' : 'identifier');
  const [v, bind] = useFields({ category: 'NON_DELIVERY', description: '', identifier: params.get('identifier') || '', platform: 'INSTAGRAM', handle: '', contact: '' });
  const [files, setFiles] = useState([]);
  const [solving, setSolving] = useState(false);
  const send = useAction(async () => {
    const body = { category: v.category, description: v.description };
    if (mode === 'identifier') body.identifier = v.identifier.trim();
    else { body.platform = v.platform; body.handle = v.handle.trim(); }
    if (!user && v.contact.trim()) body.contact = v.contact.trim();
    if (user && files.length) body.document_ids = await uploadFiles(files, 'COMPLAINT_EVIDENCE');
    if (!user) {  // بررسی امنیتی خودمیزبان (اثبات کار) فقط برای گزارش‌دهنده ناشناس
      setSolving(true);
      try { body.captcha = await solveChallenge(await api.get('/captcha/challenge', { auth: false })); } finally { setSolving(false); }
    }
    return api.post('/complaints', body);
  });
  if (send.done && send.done.reference_number) {
    return (
      <Card title="شکایت شما ثبت شد">
        <p>شماره پیگیری خود را نگه دارید؛ فقط با همین شماره می‌توانید وضعیت را ببینید:</p>
        <div className="big mono">{send.done.reference_number}</div>
        <Link className="btn" to={`/track?ref=${send.done.reference_number}`}>پیگیری وضعیت</Link>
      </Card>
    );
  }
  return (
    <Card title="ثبت شکایت یا گزارش">
      <Notice>گزارش شما به‌تنهایی به معنی اثبات تخلف نیست. پس از بررسی کارشناس و با ثبت دلیل تصمیم‌گیری می‌شود.</Notice>
      <form onSubmit={(e) => { e.preventDefault(); send.run(); }}>
        <Field label="موضوع"><Select options={optionsOf(L.category)} {...bind('category')} /></Field>
        <Field label="گزارش درباره چه کسی است؟">
          <div className="row">
            <label><input type="radio" checked={mode === 'identifier'} onChange={() => setMode('identifier')} /> شناسه فعالیت دارد</label>
            <label><input type="radio" checked={mode === 'page'} onChange={() => setMode('page')} /> فقط نام صفحه را می‌دانم</label>
          </div>
        </Field>
        {mode === 'identifier' ? (
          <Field label="شناسه فعالیت"><input className="mono" placeholder="ACT-XXXXXXXXXX-X" {...bind('identifier')} required /></Field>
        ) : (
          <div className="row">
            <Field label="پلتفرم"><Select options={optionsOf(L.platform)} {...bind('platform')} /></Field>
            <Field label="نام کاربری یا نشانی صفحه"><input className="mono" {...bind('handle')} required /></Field>
          </div>
        )}
        <Field label="شرح ماجرا" hint="حداقل ۲۰ نویسه؛ تاریخ، مبلغ و نحوه ارتباط را بنویسید."><textarea {...bind('description')} required minLength={20} /></Field>
        {user ? (
          <Field label="مستندات (اختیاری)" hint="تصویر یا PDF رسید و گفتگو؛ حداکثر ۱۰ فایل">
            <input type="file" multiple accept="image/jpeg,image/png,application/pdf" onChange={(e) => setFiles(Array.from(e.target.files || []).slice(0, 10))} />
          </Field>
        ) : (
          <Field label="راه تماس (اختیاری)" hint="فقط برای کارشناس نمایش داده می‌شود و رمزنگاری می‌شود. برای پیوست مستندات وارد شوید."><input {...bind('contact')} maxLength={100} /></Field>
        )}
        <ErrorBox error={send.error} />
        {solving ? <Notice>در حال انجام بررسی امنیتی خودکار؛ چند ثانیه صبر کنید…</Notice> : null}
        <Btn type="submit" busy={send.busy}>ثبت شکایت</Btn>
      </form>
    </Card>
  );
}
