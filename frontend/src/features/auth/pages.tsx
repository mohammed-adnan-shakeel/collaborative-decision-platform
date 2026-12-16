import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { AuthLayout } from '../../layouts/layouts';
import { Button, Field, Input, Spinner } from '../../components/ui';
import { useAuth } from '../../contexts/AuthContext';
import { useToast } from '../../contexts/ToastContext';
import { api } from '../../lib/api';

// ---------- Login ----------
const loginSchema = z.object({
  email: z.string().min(1, 'Invalid email').email('Invalid email'),
  password: z.string().min(1),
});

export function LoginPage() {
  const { login } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<{ email: string; password: string }>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  });

  async function onSubmit(data: { email: string; password: string }) {
    try {
      await login(data.email, data.password);
      navigate('/app/organizations');
    } catch (err) {
      const e = err as { code?: string; message?: string };
      if (e.code === 'email_not_verified') {
        toast.show('Email not verified. Check your inbox.', 'error');
        navigate(`/verify-email?email=${encodeURIComponent(data.email)}`);
      } else {
        toast.show(e.message || 'Login failed', 'error');
      }
    }
  }

  return (
    <AuthLayout title="Log in">
      <form onSubmit={handleSubmit(onSubmit)}>
        <Field label="Email" error={errors.email?.message}>
          <Input type="email" autoComplete="email" {...register('email')} />
        </Field>
        <Field label="Password" error={errors.password?.message}>
          <Input type="password" autoComplete="current-password" {...register('password')} />
        </Field>
        <Button type="submit" variant="primary" disabled={isSubmitting} style={{ width: '100%' }}>
          {isSubmitting ? 'Logging in…' : 'Log in'}
        </Button>
        {import.meta.env.VITE_GOOGLE_ENABLED === 'true' && (
          <a href={api.auth.googleStartUrl('login')} className="btn" style={{ width: '100%', marginTop: 12 }}>
            Sign in with Google
          </a>
        )}
      </form>
      <div style={{ marginTop: 16, textAlign: 'center', fontSize: 13 }}>
        <Link to="/forgot-password">Forgot password?</Link>
        {' · '}
        <Link to="/register">Create an account</Link>
      </div>
    </AuthLayout>
  );
}

// ---------- Register ----------
const registerSchema = z.object({
  email: z.string().email(),
  full_name: z.string().min(1, 'Name is required'),
  password: z.string().min(8, 'Password must be at least 8 characters'),
});

export function RegisterPage() {
  const turnstileRef = useRef<HTMLDivElement | null>(null);
  const tokenRef = useRef<string | undefined>(undefined);
  const siteKey = import.meta.env.VITE_TURNSTILE_SITE_KEY;
  useEffect(() => {
    if (!siteKey || !turnstileRef.current || document.querySelector('script[data-cf-turnstile]')) return;
    const s = document.createElement('script');
    s.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?onload=cdapTurnstile';
    s.async = true; s.defer = true; s.dataset.cfTurnstile = '1';
    (window as unknown as { cdapTurnstile?: () => void }).cdapTurnstile = () => {
      (window as unknown as { turnstile: { render: (el: HTMLElement, opts: { sitekey: string; callback: (t: string) => void }) => void } }).turnstile.render(turnstileRef.current!, { sitekey: siteKey, callback: (tk: string) => { tokenRef.current = tk; } });
    };
    document.head.appendChild(s);
  }, [siteKey]);
  const toast = useToast();
  const navigate = useNavigate();
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<{ email: string; full_name: string; password: string }>({
    resolver: zodResolver(registerSchema),
    defaultValues: { email: '', full_name: '', password: '' },
  });

  async function onSubmit(data: { email: string; full_name: string; password: string }) {
    try {
      await api.auth.register({ email: data.email, full_name: data.full_name, password: data.password, turnstile_token: tokenRef.current });
      toast.show('Check your email for the verification code.', 'success');
      navigate(`/verify-email?email=${encodeURIComponent(data.email)}`);
    } catch (err) {
      toast.show((err as { message?: string }).message || 'Registration failed', 'error');
    }
  }

  return (
    <AuthLayout title="Create account">
      <form onSubmit={handleSubmit(onSubmit)}>
        <Field label="Full name" error={errors.full_name?.message}>
          <Input {...register('full_name')} />
        </Field>
        <Field label="Email" error={errors.email?.message}>
          <Input type="email" autoComplete="email" {...register('email')} />
        </Field>
        <Field label="Password" error={errors.password?.message} hint="At least 8 characters">
          <Input type="password" autoComplete="new-password" {...register('password')} />
        </Field>
        {siteKey && <div ref={turnstileRef} style={{ marginBottom: 14 }} />}
        <Button type="submit" variant="primary" disabled={isSubmitting} style={{ width: '100%' }}>
          {isSubmitting ? 'Creating account…' : 'Create account'}
        </Button>
      </form>
      <div style={{ marginTop: 16, textAlign: 'center', fontSize: 13 }}>
        Already have an account? <Link to="/login">Log in</Link>
      </div>
    </AuthLayout>
  );
}

// ---------- Verify email ----------
export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const [email, setEmail] = useState(params.get('email') || '');
  const [otp, setOtp] = useState('');
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const navigate = useNavigate();

  async function verify() {
    setBusy(true);
    try {
      await api.auth.verifyEmail({ email, otp });
      toast.show('Email verified. You can now log in.', 'success');
      navigate('/login');
    } catch (err) {
      toast.show((err as { message?: string }).message || 'Verification failed', 'error');
    } finally { setBusy(false); }
  }

  async function resend() {
    try {
      await api.auth.resendVerification(email);
      toast.show('New code sent.', 'success');
    } catch { toast.show('Failed to resend code', 'error'); }
  }

  return (
    <AuthLayout title="Verify your email">
      <Field label="Email">
        <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
      </Field>
      <Field label="6-digit code">
        <Input value={otp} onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
          maxLength={6} inputMode="numeric" />
      </Field>
      <Button variant="primary" onClick={verify} disabled={busy || otp.length !== 6} style={{ width: '100%' }}>
        {busy ? 'Verifying…' : 'Verify'}
      </Button>
      <div style={{ marginTop: 16, textAlign: 'center', fontSize: 13 }}>
        Didn't get the code? <button className="btn-link" onClick={resend}>Resend</button>
      </div>
    </AuthLayout>
  );
}

// ---------- Forgot password ----------
export function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  async function submit() {
    setBusy(true);
    try {
      await api.auth.forgotPassword(email);
      setSent(true);
    } catch {
      toast.show('Something went wrong', 'error');
    } finally { setBusy(false); }
  }

  return (
    <AuthLayout title="Reset password">
      {sent ? (
        <div>
          <p>If that email is registered, a reset token has been sent.</p>
          <Link to="/reset-password">I have the token →</Link>
        </div>
      ) : (
        <>
          <Field label="Email">
            <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <Button variant="primary" onClick={submit} disabled={busy || !email} style={{ width: '100%' }}>
            {busy ? 'Sending…' : 'Send reset token'}
          </Button>
        </>
      )}
    </AuthLayout>
  );
}

// ---------- Reset password ----------
export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const [token, setToken] = useState(params.get('token') || '');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const navigate = useNavigate();

  async function submit() {
    setBusy(true);
    try {
      await api.auth.resetPassword(token, password);
      toast.show('Password reset. Please log in.', 'success');
      navigate('/login');
    } catch (err) {
      toast.show((err as { message?: string }).message || 'Reset failed', 'error');
    } finally { setBusy(false); }
  }

  return (
    <AuthLayout title="Set new password">
      <Field label="Reset token">
        <Input value={token} onChange={(e) => setToken(e.target.value)} />
      </Field>
      <Field label="New password" hint="At least 8 characters">
        <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
      </Field>
      <Button variant="primary" onClick={submit} disabled={busy || !token || password.length < 8} style={{ width: '100%' }}>
        {busy ? 'Resetting…' : 'Reset password'}
      </Button>
    </AuthLayout>
  );
}

// ---------- Google callback ----------
export function GoogleCallbackPage() {
  const { refreshUser } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        await api.refresh();
        await refreshUser();
        navigate('/app/organizations');
      } catch (err) {
        setError((err as { message?: string }).message || 'Google sign-in failed');
      }
    })();
  }, [navigate, refreshUser]);

  return (
    <AuthLayout title="Signing in…">
      {error ? (
        <div>
          <p style={{ color: 'var(--danger)' }}>{error}</p>
          <Link to="/login">Back to login</Link>
        </div>
      ) : <Spinner large />}
    </AuthLayout>
  );
}