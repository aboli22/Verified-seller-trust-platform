import {
  Fragment,
  cloneElement,
  isValidElement,
  useCallback,
  useEffect,
  useId,
  useState,
} from 'react';
import { fa, tone } from './labels.js';

export function useAsync(fn, deps = []) {
  const [state, setState] = useState({ loading: true, data: null, error: null });
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let live = true;
    setState((current) => ({ ...current, loading: true, error: null }));

    Promise.resolve()
      .then(fn)
      .then(
        (data) => { if (live) setState({ loading: false, data, error: null }); },
        (error) => { if (live) setState({ loading: false, data: null, error }); },
      );

    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const reload = useCallback(() => setTick((value) => value + 1), []);

  return { ...state, reload };
}

export function useAction(fn) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [done, setDone] = useState(null);

  const run = async (...args) => {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const result = await fn(...args);
      setDone(result === undefined ? true : result);
      return result;
    } catch (actionError) {
      setError(actionError);
      return undefined;
    } finally {
      setBusy(false);
    }
  };

  const reset = () => { setError(null); setDone(null); };

  return { run, busy, error, done, reset };
}

export function useFields(initial) {
  const [values, setValues] = useState(initial);

  const bind = (name) => ({
    value: values[name] ?? '',
    onChange: (event) => {
      const value = event.target.type === 'checkbox' ? event.target.checked : event.target.value;
      setValues((current) => ({ ...current, [name]: value }));
    },
  });

  return [values, bind, setValues];
}

export function Skeleton({ lines = 3, compact = false }) {
  return (
    <div className={`skeleton ${compact ? 'compact' : ''}`} aria-hidden="true">
      {Array.from({ length: lines }, (_, index) => (
        <span key={index} style={{ width: `${Math.max(46, 100 - index * 14)}%` }} />
      ))}
    </div>
  );
}

export const Loading = ({ label = 'در حال بارگذاری اطلاعات…' }) => (
  <div className="loading-state" role="status" aria-live="polite">
    <span className="loading-spinner" aria-hidden="true" />
    <span>{label}</span>
  </div>
);

export function ErrorBox({ error }) {
  if (!error) return null;

  const fields = error.fields && typeof error.fields === 'object' ? Object.entries(error.fields) : [];

  return (
    <div className="notice bad error-box" role="alert">
      <strong>انجام درخواست ممکن نشد</strong>
      <div>{error.message}</div>
      {fields.map(([key, value]) => (
        <div key={key}>{key}: {Array.isArray(value) ? value.join('، ') : String(value)}</div>
      ))}
      {error.correlationId ? <small>کد پیگیری خطا: {error.correlationId}</small> : null}
    </div>
  );
}

export const Notice = ({ tone: noticeTone = '', children, className = '' }) => (
  <div className={`notice ${noticeTone} ${className}`.trim()}>{children}</div>
);

export const Card = ({ title, children, className = '', actions }) => (
  <section className={`card ${className}`.trim()}>
    {title || actions ? (
      <div className="card-heading">
        {title ? <h2>{title}</h2> : <span />}
        {actions ? <div className="card-heading-actions">{actions}</div> : null}
      </div>
    ) : null}
    {children}
  </section>
);

export function PageHeader({ title, description, eyebrow, actions, children }) {
  return (
    <header className="page-header">
      <div className="page-header-copy">
        {eyebrow ? <span className="eyebrow">{eyebrow}</span> : null}
        <h1>{title}</h1>
        {description ? <p>{description}</p> : null}
        {children}
      </div>
      {actions ? <div className="page-header-actions">{actions}</div> : null}
    </header>
  );
}

export function Field({ label, hint, children, htmlFor, required = false }) {
  const generatedId = useId();
  const controlId = htmlFor || generatedId;

  let control = children;
  if (isValidElement(children) && !children.props.id) {
    control = cloneElement(children, { id: controlId });
  }

  return (
    <div className="field">
      <label htmlFor={controlId}>
        {label}
        {required ? <span className="required-mark"> *</span> : null}
      </label>
      {control}
      {hint ? <span className="hint">{hint}</span> : null}
    </div>
  );
}

export const Btn = ({ busy, children, kind = '', disabled = false, className = '', ...rest }) => (
  <button
    className={`btn ${kind} ${className}`.trim()}
    disabled={busy || disabled}
    aria-busy={busy || undefined}
    {...rest}
  >
    {busy ? (<><span className="button-spinner" aria-hidden="true" />لطفاً صبر کنید…</>) : children}
  </button>
);

export const Badge = ({ map, value, children }) => (
  <span className={`badge ${tone(value)}`}>{children || fa(map, value)}</span>
);

export const Select = ({ options, ...rest }) => (
  <select {...rest}>
    {options.map(([value, label]) => (<option key={value} value={value}>{label}</option>))}
  </select>
);

export const optionsOf = (map, include) => (
  Object.entries(map).filter(([key]) => !include || include.includes(key))
);

export function KV({ items }) {
  const visibleItems = items.filter(([, value]) => value !== undefined && value !== null && value !== '');

  return (
    <dl className="kv">
      {visibleItems.map(([key, value]) => (
        <Fragment key={key}>
          <dt>{key}</dt>
          <dd>{value}</dd>
        </Fragment>
      ))}
    </dl>
  );
}

export function EmptyState({ title = 'موردی وجود ندارد', description, action, icon = '○' }) {
  return (
    <div className="empty-state">
      <span className="empty-state-icon" aria-hidden="true">{icon}</span>
      <h3>{title}</h3>
      {description ? <p>{description}</p> : null}
      {action ? <div className="actions">{action}</div> : null}
    </div>
  );
}

export function Table({ cols, rows, empty = 'موردی وجود ندارد.', emptyDescription }) {
  if (!rows || rows.length === 0) {
    return <EmptyState title={empty} description={emptyDescription} icon="≡" />;
  }

  return (
    <div className="tablewrap">
      <table>
        <thead>
          <tr>
            {cols.map((column) => (<th key={column.title} scope="col">{column.title}</th>))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr key={row.id || rowIndex}>
              {cols.map((column) => (<td key={column.title}>{column.render(row)}</td>))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function StatCard({ label, value, hint, tone: statTone = '', icon }) {
  return (
    <article className={`stat-card ${statTone}`.trim()}>
      <div className="stat-card-top">
        {icon ? <span className="stat-card-icon" aria-hidden="true">{icon}</span> : null}
        <span className="stat-card-label">{label}</span>
      </div>
      <div className="stat-card-value">{value}</div>
      {hint ? <div className="stat-card-hint">{hint}</div> : null}
    </article>
  );
}

export function Stepper({ steps }) {
  return (
    <ol className="stepper">
      {steps.map((step, index) => {
        const state = step.done ? 'done' : step.current ? 'current' : 'pending';

        return (
          <li className={`stepper-item ${state}`} key={step.label}>
            <div className="stepper-marker" aria-hidden="true">{step.done ? '✓' : index + 1}</div>
            <div className="stepper-content">
              <div className="stepper-title-row">
                <strong>{step.label}</strong>
                {step.done ? <span className="step-state done">انجام‌شده</span> : null}
                {step.current ? <span className="step-state current">قدم بعدی</span> : null}
              </div>
              {step.description ? <p>{step.description}</p> : null}
              {step.action ? <div className="actions">{step.action}</div> : null}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export function Tree({ data }) {
  if (data === null || data === undefined) return <span>—</span>;
  if (typeof data !== 'object') return <span>{String(data)}</span>;

  if (Array.isArray(data)) {
    return (<ol>{data.map((value, index) => (<li key={index}><Tree data={value} /></li>))}</ol>);
  }

  return (
    <dl className="kv">
      {Object.entries(data).map(([key, value]) => (
        <Fragment key={key}>
          <dt>{key}</dt>
          <dd><Tree data={value} /></dd>
        </Fragment>
      ))}
    </dl>
  );
}

export function CopyBox({ text }) {
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2500);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="copy-box">
      <div className="codebox mono">{text}</div>
      <div className="actions">
        <button type="button" className="btn secondary" onClick={copy}>
          {copied ? 'کپی شد' : 'کپی'}
        </button>
      </div>
      {copied ? <span className="sr-only" role="status">متن در حافظه کپی شد.</span> : null}
    </div>
  );
}

export function Toast({ tone: toastTone = 'ok', children, duration = 5000, onClose }) {
  useEffect(() => {
    if (!onClose || duration <= 0) return undefined;
    const timeout = window.setTimeout(onClose, duration);
    return () => window.clearTimeout(timeout);
  }, [duration, onClose]);

  return (
    <div className={`toast ${toastTone}`} role="status">
      <div>{children}</div>
      {onClose ? (
        <button type="button" className="toast-close" aria-label="بستن پیام" onClick={onClose}>×</button>
      ) : null}
    </div>
  );
}

// نمایش مدرک خصوصی کارشناس: فایل با توکن دریافت و فقط در مرورگر نمایش داده می‌شود.
export function DocViewer({ path, mime, label }) {
  const [url, setUrl] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [kind, setKind] = useState(mime || '');

  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);

  const load = async () => {
    setBusy(true);
    setError(null);
    try {
      const { api } = await import('./api.js');
      const blob = await api.blob(path);
      if (url) URL.revokeObjectURL(url);
      setKind(blob.type || mime || '');
      setUrl(URL.createObjectURL(blob));
    } catch (loadError) {
      setError(loadError);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="document-viewer">
      <Btn type="button" kind="secondary" busy={busy} onClick={load}>
        {label || 'نمایش مدرک'}
      </Btn>
      <ErrorBox error={error} />
      {url && kind.startsWith('image/') ? (
        <img src={url} alt="مدرک بارگذاری‌شده" className="document-preview" />
      ) : null}
      {url && kind.startsWith('video/') ? (
        <video src={url} controls className="document-preview">
          مرورگر شما نمایش ویدیو را پشتیبانی نمی‌کند.
        </video>
      ) : null}
      {url && kind === 'application/pdf' ? (
        <div className="actions">
          <a className="btn secondary" href={url} target="_blank" rel="noopener noreferrer">
            بازکردن PDF در برگه جدید
          </a>
        </div>
      ) : null}
    </div>
  );
}

export const Pager = ({ page, setPage, hasNext }) => (
  <nav className="pager" aria-label="صفحه‌بندی">
    <button type="button" className="btn secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
      قبلی
    </button>
    <span className="pager-current">صفحه {page}</span>
    <button type="button" className="btn secondary" disabled={!hasNext} onClick={() => setPage(page + 1)}>
      بعدی
    </button>
  </nav>
);