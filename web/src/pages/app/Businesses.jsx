import { Link } from 'react-router-dom';
import { api } from '../../api.js';
import { L, fa } from '../../labels.js';
import { Btn, Card, ErrorBox, Field, Loading, Notice, Select, Table, optionsOf, useAction, useAsync, useFields } from '../../ui.jsx';

export default function Businesses() {
  const list = useAsync(() => api.get('/businesses'), []);
  const [v, bind, setV] = useFields({ name: '', business_type: 'SHOP', description: '', public_phone: '', public_address: '' });
  const create = useAction(async () => { await api.post('/businesses', v); setV({ name: '', business_type: 'SHOP', description: '', public_phone: '', public_address: '' }); list.reload(); });
  if (list.loading) return <Loading />;
  if (list.error) return <ErrorBox error={list.error} />;
  return (
    <>
      <Card title="کسب‌وکارهای من">
        <Table cols={[
          { title: 'نام', render: (b) => <Link to={`/app/businesses/${b.id}`}>{b.name}</Link> },
          { title: 'نوع', render: (b) => fa('btype', b.business_type) },
        ]} rows={list.data} empty="هنوز کسب‌وکاری ثبت نکرده‌اید." />
      </Card>
      <Card title="ثبت کسب‌وکار جدید">
        <Notice>ثبت کسب‌وکار فقط پس از تأیید هویت ممکن است. نشانی باید «محل کسب‌وکار» باشد، نه نشانی منزل (برای فروشگاه‌ها در گواهی عمومی نمایش داده می‌شود).</Notice>
        <form onSubmit={(e) => { e.preventDefault(); create.run(); }}>
          <div className="row">
            <Field label="نام فعالیت"><input {...bind('name')} required minLength={2} /></Field>
            <Field label="نوع"><Select options={optionsOf(L.btype)} {...bind('business_type')} /></Field>
          </div>
          <Field label="توضیحات"><textarea {...bind('description')} /></Field>
          <div className="row">
            <Field label="تلفن عمومی (اختیاری)" hint="فقط با رضایت شما نمایش داده می‌شود."><input className="mono" {...bind('public_phone')} /></Field>
            <Field label="نشانی محل کسب‌وکار (اختیاری)"><input {...bind('public_address')} /></Field>
          </div>
          <ErrorBox error={create.error} /><Btn type="submit" busy={create.busy}>ثبت</Btn>
        </form>
      </Card>
    </>
  );
}
