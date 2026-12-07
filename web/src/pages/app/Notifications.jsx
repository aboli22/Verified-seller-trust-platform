import { api } from '../../api.js';
import { fmtDate } from '../../labels.js';
import { Btn, Card, ErrorBox, Loading, useAction, useAsync } from '../../ui.jsx';

export default function Notifications() {
  const { data, error, loading, reload } = useAsync(() => api.get('/notifications'), []);
  const readOne = useAction(async (id) => { await api.post(`/notifications/${id}/read`); reload(); });
  const readAll = useAction(async () => { await api.post('/notifications/read-all'); reload(); });
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  return (
    <Card title="اعلان‌ها">
      <div className="actions"><Btn type="button" kind="secondary" busy={readAll.busy} onClick={() => readAll.run()}>علامت‌گذاری همه به‌عنوان خوانده‌شده</Btn></div>
      <ErrorBox error={readOne.error || readAll.error} />
      {data.results.length === 0 ? <p className="muted">اعلانی ندارید.</p> : (
        <ul className="timeline">
          {data.results.map((n) => (
            <li key={n.id} style={{ fontWeight: n.read_at ? 400 : 700 }}>
              {n.message} <span className="muted">{fmtDate(n.created_at)}</span>{' '}
              {!n.read_at ? <button type="button" className="btn secondary" onClick={() => readOne.run(n.id)}>خوانده شد</button> : null}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
