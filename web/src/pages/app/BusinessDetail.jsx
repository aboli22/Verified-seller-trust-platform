import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../../api.js';
import { L, fa, fmtDate } from '../../labels.js';
import { Badge, Btn, Card, CopyBox, ErrorBox, Field, KV, Loading, Notice, Select, optionsOf, useAction, useAsync, useFields } from '../../ui.jsx';

const CHECK_MSG = {
  VERIFIED: ['ok', 'مالکیت صفحه تأیید شد.'],
  PENDING_REVIEW: ['warn', 'درخواست برای بررسی کارشناس ثبت شد. پس از بررسی، نتیجه به شما اعلام می‌شود.'],
  DISPUTE_PENDING: ['warn', 'این صفحه قبلاً برای کسب‌وکار دیگری تأیید شده است؛ اختلاف مالکیت ثبت شد و کارشناس بررسی می‌کند.'],
  NOT_FOUND: ['warn', 'رکورد یا کد هنوز دیده نشد. پس از انتشار DNS دوباره تلاش کنید.'],
  TOO_MANY_CHECKS: ['bad', 'تعداد بررسی‌ها از حد مجاز گذشت؛ تأیید را از نو شروع کنید.'],
};
const MISSING = { IDENTITY_NOT_VERIFIED: 'هویت مالک هنوز تأیید نشده است', NO_VERIFIED_ACCOUNT: 'حداقل یک صفحه تأییدشده لازم است' };

function AccountRow({ acc, reload }) {
  const [info, setInfo] = useState(null);
  const [result, setResult] = useState(null);
  const method = acc.platform === 'WEBSITE' ? 'DNS_TXT' : 'BIO_CODE';
  const start = useAction(async () => { setResult(null); setInfo(await api.post(`/digital-accounts/${acc.id}/verification`, { method })); reload(); });
  const check = useAction(async () => { setResult(await api.post(`/digital-accounts/${acc.id}/verification/check`)); reload(); });
  const remove = useAction(async () => { await api.post(`/digital-accounts/${acc.id}/remove`, { reason: 'حذف توسط مالک' }); reload(); });
  const startable = ['UNVERIFIED', 'FAILED', 'EXPIRED', 'DISPUTED'].includes(acc.ownership_status);
  const msg = result && CHECK_MSG[result.result];
  return (
    <div className="notice">
      <strong>{fa('platform', acc.platform)}</strong> <span className="mono">{acc.handle}</span> <Badge map="ownership" value={acc.ownership_status} />
      {acc.expires_at && acc.ownership_status === 'VERIFIED' ? <span className="muted"> — اعتبار تا {fmtDate(acc.expires_at)}</span> : null}
      {acc.last_challenge && acc.last_challenge.note ? <div className="muted">پیام کارشناس: {acc.last_challenge.note}</div> : null}
      {acc.ownership_status === 'DISPUTED' ? <Notice tone="warn">این صفحه در اختلاف مالکیت است و نمایش عمومی ندارد.</Notice> : null}
      <div className="actions">
        {startable ? <Btn type="button" kind="secondary" busy={start.busy} onClick={() => start.run()}>شروع تأیید مالکیت</Btn> : null}
        {acc.last_challenge && acc.last_challenge.state === 'ISSUED' ? <Btn type="button" busy={check.busy} onClick={() => check.run()}>بررسی</Btn> : null}
        {acc.ownership_status !== 'REVOKED' ? <Btn type="button" kind="danger" busy={remove.busy} onClick={() => { if (window.confirm('این صفحه از فهرست شما حذف شود؟')) remove.run(); }}>حذف</Btn> : null}
      </div>
      <ErrorBox error={start.error || check.error || remove.error} />
      {msg ? <Notice tone={msg[0]}>{msg[1]}</Notice> : null}
      {info ? (
        <div>
          <p>{info.instructions.text}</p>
          {info.instructions.code ? <CopyBox text={info.instructions.code} /> : null}
          {info.instructions.record_name ? <KV items={[['نوع رکورد', info.instructions.record_type], ['نام', <span key="n" className="mono">{info.instructions.record_name}</span>], ['مقدار', <span key="v" className="mono">{info.instructions.record_value}</span>]]} /> : null}
          <p className="muted">اعتبار تا {fmtDate(info.expires_at)}</p>
        </div>
      ) : null}
      {acc.ownership_status === 'VERIFIED' ? (
        <div>
          <p className="hint">این لینک اختصاصی را در بیو همین صفحه قرار دهید تا مخاطب بتواند اصالت صفحه را بسنجد:</p>
          <CopyBox text={`${window.location.origin}/a/${acc.public_link_token}`} />
        </div>
      ) : null}
    </div>
  );
}

export default function BusinessDetail() {
  const { id } = useParams();
  const biz = useAsync(() => api.get(`/businesses/${id}`), [id]);
  const accs = useAsync(() => api.get(`/businesses/${id}/digital-accounts`), [id]);
  const aid = useAsync(() => api.get(`/businesses/${id}/activity-id`), [id]);
  const [v, bind] = useFields({ name: '', business_type: '', description: '', public_phone: '', public_address: '' });
  const [edit, setEdit] = useState(false);
  const [np, nbind, setNp] = useFields({ platform: 'INSTAGRAM', handle: '' });
  const save = useAction(async () => {
    const b = biz.data; const body = {};
    ['name', 'business_type', 'description', 'public_phone', 'public_address'].forEach((k) => { if (v[k] !== '' && v[k] !== b[k]) body[k] = v[k]; });
    if (Object.keys(body).length) await api.patch(`/businesses/${id}`, body);
    setEdit(false); biz.reload();
  });
  const consent = useAction(async (field, on) => { await api.put(`/businesses/${id}/disclosure`, { field, consent: on }); biz.reload(); });
  const add = useAction(async () => { await api.post(`/businesses/${id}/digital-accounts`, np); setNp({ platform: np.platform, handle: '' }); accs.reload(); });
  const issue = useAction(async () => { await api.post(`/businesses/${id}/activity-id`); aid.reload(); accs.reload(); });
  const renew = useAction(async () => { await api.post(`/businesses/${id}/activity-id/renew`); aid.reload(); });

  if (biz.loading || accs.loading || aid.loading) return <Loading />;
  const err = biz.error || accs.error || aid.error;
  if (err) return <ErrorBox error={err} />;
  const b = biz.data; const a = aid.data;
  const consentOf = (f) => !!(b.disclosure_consent || {})[f];
  return (
    <>
      <Card title={b.name}>
        <KV items={[['نوع', fa('btype', b.business_type)], ['تلفن عمومی', b.public_phone], ['نشانی', b.public_address], ['توضیحات', b.description]]} />
        <div className="actions"><Btn type="button" kind="secondary" onClick={() => { setEdit(!edit); }}>{edit ? 'بستن ویرایش' : 'ویرایش'}</Btn></div>
        {edit ? (
          <form onSubmit={(e) => { e.preventDefault(); save.run(); }}>
            <Notice tone="warn">پس از صدور شناسه، تغییر نام یا نوع فعالیت نیازمند بررسی مجدد است. فقط فیلدهای تغییرکرده ارسال می‌شود.</Notice>
            <div className="row">
              <Field label="نام"><input {...bind('name')} placeholder={b.name} /></Field>
              <Field label="نوع"><Select options={[['', '— بدون تغییر —'], ...optionsOf(L.btype)]} {...bind('business_type')} /></Field>
            </div>
            <Field label="توضیحات"><textarea {...bind('description')} placeholder={b.description} /></Field>
            <div className="row">
              <Field label="تلفن عمومی"><input className="mono" {...bind('public_phone')} placeholder={b.public_phone} /></Field>
              <Field label="نشانی محل کسب‌وکار"><input {...bind('public_address')} placeholder={b.public_address} /></Field>
            </div>
            <ErrorBox error={save.error} /><Btn type="submit" busy={save.busy}>ذخیره</Btn>
          </form>
        ) : null}
      </Card>

      <Card title="نمایش عمومی اطلاعات تماس">
        <p className="muted">{b.business_type === 'SHOP' || b.business_type === 'SERVICE' ? 'نشانی فروشگاه به‌طور پیش‌فرض در گواهی نمایش داده می‌شود؛ شماره تلفن فقط با رضایت شما.' : 'شماره و نشانی فقط با رضایت صریح شما نمایش داده می‌شود و هر زمان می‌توانید پس بگیرید.'}</p>
        {[['PHONE', 'نمایش شماره تلفن'], ['ADDRESS', 'نمایش نشانی']].map(([f, label]) => (
          <label key={f} style={{ display: 'block' }}><input type="checkbox" checked={consentOf(f)} disabled={consent.busy} onChange={(e) => consent.run(f, e.target.checked)} /> {label}</label>
        ))}
        <ErrorBox error={consent.error} />
      </Card>

      <Card title="صفحات و کانال‌ها">
        {accs.data.length === 0 ? <p className="muted">هنوز صفحه‌ای ثبت نشده است.</p> : accs.data.map((acc) => <AccountRow key={acc.id} acc={acc} reload={accs.reload} />)}
        <h3>افزودن صفحه</h3>
        <form onSubmit={(e) => { e.preventDefault(); add.run(); }}>
          <div className="row">
            <Field label="پلتفرم"><Select options={optionsOf(L.platform)} {...nbind('platform')} /></Field>
            <Field label="نام کاربری یا نشانی" hint="رمز عبور صفحه را هیچ‌وقت وارد نکنید."><input className="mono" {...nbind('handle')} required /></Field>
          </div>
          <ErrorBox error={add.error} /><Btn type="submit" busy={add.busy}>افزودن</Btn>
        </form>
      </Card>

      <Card title="شناسه فعالیت">
        {a.issued ? (
          <>
            <div className="big mono">{a.identifier}</div>
            <KV items={[['وضعیت', <Badge key="s" map="activity" value={a.status} />], ['صدور', fmtDate(a.issued_at)], ['اعتبار تا', fmtDate(a.expires_at)], ['محدوده تعلیق', a.status_scope]]} />
            <p><Link to={`/v/${a.identifier}`}>مشاهده گواهی عمومی</Link></p>
            <img className="qr" src={`/api/v1/activity-ids/${a.identifier}/qr`} alt="QR گواهی" />
            <ErrorBox error={renew.error} />
            {['ACTIVE', 'EXPIRED'].includes(a.status) ? <Btn type="button" kind="secondary" busy={renew.busy} onClick={() => renew.run()}>تمدید</Btn> : null}
          </>
        ) : (
          <>
            {a.eligible ? <Notice tone="ok">شرایط صدور شناسه کامل است.</Notice> : <Notice tone="warn">هنوز واجد شرایط نیستید: {(a.missing || []).map((m) => MISSING[m] || m).join('، ')}.</Notice>}
            <ErrorBox error={issue.error} />
            <Btn type="button" busy={issue.busy} disabled={!a.eligible} onClick={() => issue.run()}>دریافت شناسه فعالیت</Btn>
          </>
        )}
      </Card>
    </>
  );
}
