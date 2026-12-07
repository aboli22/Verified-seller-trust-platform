import { useState } from 'react';
import { api, uploadFiles } from '../../api.js';
import { L, fa, fmtDate } from '../../labels.js';
import { Badge, Btn, Card, ErrorBox, Field, Loading, Notice, Select, Table, optionsOf, useAction, useAsync, useFields } from '../../ui.jsx';

const missing = (e) => (e.status === 404 ? null : Promise.reject(e));

export default function Identity() {
  const person = useAsync(() => api.get('/persons/me').catch(missing), []);
  const docs = useAsync(() => api.get('/documents'), []);
  const reqs = useAsync(() => api.get('/verifications/mine'), []);
  const [pf, pbind] = useFields({ person_type: 'NATURAL', display_name: '' });
  const [idf, ibind, setIdf] = useFields({ legal_name: '', national_id: '', address: '', registration_no: '' });
  const [kind, setKind] = useState('ID_CARD');
  const [file, setFile] = useState(null);
  const [picked, setPicked] = useState({});
  const [note, setNote] = useState('');
  const [live, setLive] = useState(null);

  const saveProfile = useAction(async () => { await api.put('/persons/me', pf); person.reload(); });
  const saveIdentity = useAction(async () => { await api.put('/persons/me/identity', idf); setIdf({ legal_name: '', national_id: '', address: '', registration_no: '' }); return true; });
  const upload = useAction(async () => { await uploadFiles([file], kind); setFile(null); docs.reload(); });
  const liveness = useAction(async () => setLive(await api.post('/verifications/liveness-challenge')));
  const ids = Object.keys(picked).filter((k) => picked[k]);
  const submit = useAction(async () => { await api.post('/verifications', { document_ids: ids, liveness_id: live.id }); setLive(null); setPicked({}); person.reload(); reqs.reload(); });
  const supplement = useAction(async (id) => { await api.post(`/verifications/${id}/supplement`, { document_ids: ids, note }); setPicked({}); setNote(''); person.reload(); reqs.reload(); });

  if (person.loading || docs.loading || reqs.loading) return <Loading />;
  const err = person.error || docs.error || reqs.error;
  if (err) return <ErrorBox error={err} />;
  const p = person.data;
  const locked = p && ['PENDING_VERIFICATION', 'VERIFIED'].includes(p.verification_status);
  const canSubmit = p && ['DRAFT', 'REJECTED'].includes(p.verification_status);
  const docPicker = (
    <Table cols={[
      { title: '', render: (d) => <input type="checkbox" checked={!!picked[d.id]} onChange={(e) => setPicked({ ...picked, [d.id]: e.target.checked })} /> },
      { title: 'نوع', render: (d) => fa('doc', d.kind) }, { title: 'حجم', render: (d) => `${Math.ceil(d.size / 1024)} KB` }, { title: 'زمان', render: (d) => fmtDate(d.uploaded_at) },
    ]} rows={docs.data} empty="هنوز مدرکی بارگذاری نکرده‌اید." />
  );
  return (
    <>
      {p ? <Notice>وضعیت احراز هویت: <Badge map="verification" value={p.verification_status} /></Notice> : null}
      {locked ? <Notice tone="warn">اطلاعات در حال بررسی یا تأییدشده است و از این صفحه قابل ویرایش نیست.</Notice> : null}

      <Card title="۱) پروفایل">
        <form onSubmit={(e) => { e.preventDefault(); saveProfile.run(); }}>
          <div className="row">
            <Field label="نوع شخص"><Select options={optionsOf(L.person)} {...pbind('person_type')} disabled={locked} /></Field>
            <Field label="نام نمایشی (عمومی)" hint="در گواهی عمومی نمایش داده می‌شود."><input {...pbind('display_name')} required disabled={locked} placeholder={p ? p.display_name : ''} /></Field>
          </div>
          <ErrorBox error={saveProfile.error} /><Btn type="submit" busy={saveProfile.busy} disabled={locked}>ذخیره پروفایل</Btn>
        </form>
      </Card>

      <Card title="۲) اطلاعات هویتی">
        <Notice>این اطلاعات رمزنگاری می‌شوند، در صفحه عمومی نمایش داده نمی‌شوند و فقط کارشناس ارجاع‌شده می‌بیند. به همین دلیل پس از ذخیره دوباره نمایش داده نمی‌شوند.</Notice>
        <form onSubmit={(e) => { e.preventDefault(); saveIdentity.run(); }}>
          <div className="row">
            <Field label="نام و نام خانوادگی (طبق کارت)"><input {...ibind('legal_name')} required disabled={locked || !p} /></Field>
            <Field label={p && p.person_type === 'LEGAL' ? 'شناسه ملی شخص حقوقی (۱۱ رقم)' : 'کد ملی'}><input className="mono" inputMode="numeric" {...ibind('national_id')} required disabled={locked || !p} /></Field>
          </div>
          <Field label="نشانی"><input {...ibind('address')} disabled={locked || !p} /></Field>
          {p && p.person_type === 'LEGAL' ? <Field label="شماره ثبت"><input {...ibind('registration_no')} disabled={locked} /></Field> : null}
          <ErrorBox error={saveIdentity.error} />
          {saveIdentity.done ? <Notice tone="ok">ذخیره شد.</Notice> : null}
          <Btn type="submit" busy={saveIdentity.busy} disabled={locked || !p}>ذخیره اطلاعات هویتی</Btn>
        </form>
      </Card>

      <Card title="۳) مدارک">
        <p className="muted">کارت شناسایی (عکس واضح) و عکس یا ویدیوی چهره الزامی است؛ برای شخص حقوقی مجوز و مدرک نمایندگی هم لازم است.</p>
        <form onSubmit={(e) => { e.preventDefault(); if (file) upload.run(); }}>
          <div className="row">
            <Field label="نوع مدرک"><Select options={optionsOf(L.doc, ['ID_CARD', 'FACE_MEDIA', 'BUSINESS_LICENSE', 'AUTHORITY_LETTER'])} value={kind} onChange={(e) => setKind(e.target.value)} /></Field>
            <Field label="فایل (JPG، PNG، PDF یا ویدیوی چهره)"><input type="file" accept="image/jpeg,image/png,application/pdf,video/mp4,video/webm" onChange={(e) => setFile(e.target.files && e.target.files[0])} /></Field>
          </div>
          <ErrorBox error={upload.error} /><Btn type="submit" busy={upload.busy} disabled={!file}>بارگذاری</Btn>
        </form>
      </Card>

      {canSubmit ? (
        <Card title="۴) ارسال برای بررسی">
          <Notice>برای ضدجعل بودن، ابتدا «کد چهره» بگیرید و در عکس یا ویدیوی چهره، همان کد را روی کاغذ در دست داشته باشید؛ سپس همان مدرک را بارگذاری و انتخاب کنید. کد ۳۰ دقیقه اعتبار دارد.</Notice>
          <Btn type="button" kind="secondary" busy={liveness.busy} onClick={() => liveness.run()}>دریافت کد چهره</Btn>
          <ErrorBox error={liveness.error} />
          {live ? <div className="codebox mono">{live.code}</div> : null}
          <h3>مدارک این درخواست را انتخاب کنید</h3>
          {docPicker}
          <ErrorBox error={submit.error} />
          <Btn type="button" busy={submit.busy} disabled={!live || ids.length === 0} onClick={() => submit.run()}>ارسال درخواست احراز</Btn>
        </Card>
      ) : null}

      <Card title="درخواست‌های من">
        <Table cols={[
          { title: 'ثبت', render: (r) => fmtDate(r.submitted_at) }, { title: 'وضعیت', render: (r) => <Badge map="verification" value={r.status} /> },
          { title: 'پیام کارشناس', render: (r) => r.decision_reason || '—' },
          { title: '', render: (r) => (r.status === 'NEEDS_MORE_INFO' ? <span className="muted">مدرک تکمیلی را انتخاب و بفرستید ↓</span> : null) },
        ]} rows={reqs.data} empty="درخواستی ثبت نشده است." />
        {reqs.data.filter((r) => r.status === 'NEEDS_MORE_INFO').map((r) => (
          <div key={r.id} className="notice warn">
            <strong>تکمیل مدارک</strong>
            {docPicker}
            <Field label="توضیح (اختیاری)"><input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
            <ErrorBox error={supplement.error} />
            <Btn type="button" busy={supplement.busy} disabled={ids.length === 0} onClick={() => supplement.run(r.id)}>ارسال مدارک تکمیلی</Btn>
          </div>
        ))}
      </Card>
    </>
  );
}
