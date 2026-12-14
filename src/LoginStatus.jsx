import React from 'react';
import { Check, CircleAlert, LockKeyhole } from 'lucide-react';

export default function LoginStatus({ login }) {
  if (!login) return null;
  const completed = login.state === 'completed';
  const configuration = login.state === 'configuration_required';
  const warnings = login.steps.some((step) => step.state === 'warning');
  const title = completed ? (warnings ? 'Login concluído com aviso' : 'Login concluído') : configuration ? 'Login aguardando configuração' : 'Login interrompido';
  return (
    <div className={`login-status ${completed ? 'login-completed' : 'login-stopped'}`} role="status">
      <div className="login-status-heading"><span className="login-state-icon">{completed ? <Check size={17} /> : configuration ? <LockKeyhole size={16} /> : <CircleAlert size={17} />}</span><div><strong>{title}</strong><p>{completed ? `Sessão autenticada · ${login.steps.length} etapas executadas` : login.error}</p></div></div>
      {login.userId && <div className="login-user"><span>USUÁRIO DA CONTA</span><code>{login.userId}</code></div>}
      {completed && login.summary?.wallet && <div className="login-balance"><span>Saldo retornado pela API</span><strong>{String(login.summary.wallet.cashBalance)} <small>{login.summary.wallet.currency || 'BRL'}</small></strong></div>}
    </div>
  );
}
