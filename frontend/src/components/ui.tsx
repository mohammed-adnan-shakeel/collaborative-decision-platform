import { cloneElement, forwardRef, isValidElement, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactElement, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes, useId, useState } from 'react';

export function Button({ variant = 'default', size, className = '', ...props }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'default' | 'primary' | 'danger' | 'link'; size?: 'sm' }) {
  const variantCls = variant === 'primary' ? 'btn-primary' : variant === 'danger' ? 'btn-danger' : variant === 'link' ? 'btn-link' : '';
  const sizeCls = size === 'sm' ? 'btn-sm' : '';
  return <button className={`btn ${variantCls} ${sizeCls} ${className}`} {...props} />;
}

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input(props, ref) {
  return <input ref={ref} className="input" {...props} />;
});

export const TextArea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(function TextArea(props, ref) {
  return <textarea ref={ref} className="textarea" {...props} />;
});

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function Select(props, ref) {
  return <select ref={ref} className="select" {...props} />;
});

export function Spinner({ large }: { large?: boolean }) {
  return <div className={`spinner ${large ? 'spinner-lg' : ''}`} role="status" aria-label="Loading" />;
}

export function Badge({ children, variant }: { children: ReactNode; variant?: string }) {
  return <span className={`badge ${variant ? `badge-${variant}` : ''}`}>{children}</span>;
}

export function EmptyState({ title, description, action }: { title: string; description?: string; action?: ReactNode }) {
  return (
    <div className="empty-state">
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}

export function Field({ label, error, hint, children }: { label: string; error?: string; hint?: string; children: ReactNode }) {
  const aid = useId(); const el = isValidElement(children) ? (children as ReactElement<{ id?: string }>) : null; const cid = el ? (el.props.id || aid) : undefined; const ctrl = el && !el.props.id ? cloneElement(el, { id: cid }) : children;
  return (
    <div className="field">
      <label htmlFor={cid}>{label}</label>
      {ctrl}
      {hint && !error && <div className="field-hint">{hint}</div>}
      {error && <div className="field-error">{error}</div>}
    </div>
  );
}

export function Modal({ title, onClose, children, actions }: {
  title: string; onClose: () => void; children: ReactNode; actions?: ReactNode;
}) {
  return (
    <div className="modal-backdrop" onClick={onClose} role="dialog" aria-modal="true" aria-label={title}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2 className="modal-title">{title}</h2>
        {children}
        {actions && <div className="modal-actions">{actions}</div>}
      </div>
    </div>
  );
}

export function ConfirmDialog({ title, message, confirmLabel = 'Confirm', danger, onConfirm, onCancel }: {
  title: string; message: string; confirmLabel?: string; danger?: boolean;
  onConfirm: () => unknown | Promise<unknown>; onCancel: () => void;
}) {
  const [busy, setBusy] = useState(false);
  async function handle() {
    setBusy(true);
    try { await onConfirm(); } finally { setBusy(false); }
  }
  return (
    <Modal
      title={title} onClose={busy ? () => {} : onCancel}
      actions={
        <>
          <Button onClick={onCancel} disabled={busy}>Cancel</Button>
          <Button variant={danger ? 'danger' : 'primary'} onClick={handle} disabled={busy}>
            {busy ? '…' : confirmLabel}
          </Button>
        </>
      }
    >
      <p>{message}</p>
    </Modal>
  );
}

export function TagInput({ value, onChange, placeholder }: {
  value: string[]; onChange: (tags: string[]) => void; placeholder?: string;
}) {
  const [input, setInput] = useState('');
  function add() {
    const t = input.trim().toLowerCase();
    if (!t) return;
    if (!value.includes(t)) onChange([...value, t]);
    setInput('');
  }
  return (
    <div>
      <div className="row-gap" style={{ flexWrap: 'wrap', marginBottom: 8 }}>
        {value.map((tag) => (
          <span key={tag} className="badge">
            {tag}
            <button
              type="button" onClick={() => onChange(value.filter((t) => t !== tag))}
              style={{ marginLeft: 6, background: 'none', border: 'none', cursor: 'pointer', color: 'inherit' }}
              aria-label={`Remove ${tag}`}
            >×</button>
          </span>
        ))}
      </div>
      <div className="row-gap">
        <Input
          value={input} onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add(); } }}
          placeholder={placeholder || 'Add tag and press Enter'}
        />
        <Button type="button" onClick={add}>Add</Button>
      </div>
    </div>
  );
}