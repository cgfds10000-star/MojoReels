import React from 'react';
import { parse, stringify } from 'lossless-json';

function bodyOf(item) {
  const raw = item.response.raw;
  if (item.response.format === 'json') {
    try { return stringify(parse(raw), null, 2); }
    catch { /* Keep nonstandard JSON and duplicate keys exactly as received. */ }
  }
  return raw || '(resposta vazia)';
}

function responsesOf(run) {
  return run.result ? [{ ...run.result, name: 'anonymouslogin' }, ...(run.result.login?.steps || [])] : [];
}

function responseTitle(item, index) {
  return `[${String(index + 1).padStart(2, '0')}] ${item.request.method} ${item.request.endpoint || item.name}`;
}

function responseStatus(item) {
  const duration = (item.upstream.durationMs / 1000).toLocaleString('pt-BR', { maximumFractionDigits: 2 });
  return `${item.upstream.status ? `HTTP ${item.upstream.status}` : 'Sem resposta HTTP'} · ${duration} s`;
}

function loginLines(login) {
  if (!login) return [];
  const lines = [];
  if (login.state === 'completed') {
    const warning = login.steps.some((step) => step.state === 'warning');
    lines.push(warning ? '[login] Concluído com aviso.' : '[login] Concluído.');
  } else if (login.state === 'configuration_required') {
    lines.push('[login] Aguardando configuração.');
  } else {
    lines.push('[login] Interrompido.');
  }
  if (login.userId) lines.push(`[usuário] ${login.userId}`);
  if (login.error) lines.push(`[erro] ${login.error}`);
  if (login.state === 'completed' && login.summary?.wallet) {
    const wallet = login.summary.wallet;
    lines.push(`[saldo] ${String(wallet.cashBalance)} ${wallet.currency || 'BRL'}`);
  }
  return lines;
}

export function formatTranscript(runs) {
  return runs.map((run) => {
    const lines = [`~ $ login ${run.androidId}`];
    if (run.state === 'running') lines.push('Executando criação e login…');
    for (const [index, item] of responsesOf(run).entries()) {
      lines.push('', responseTitle(item, index), responseStatus(item), bodyOf(item));
    }
    if (run.error) lines.push(`[erro] ${run.error}`);
    lines.push(...loginLines(run.result?.login));
    return lines.join('\n');
  }).join('\n\n');
}

// React escapes every token. Upstream HTML and scripts are always plain text.
function JsonBody({ item }) {
  const text = bodyOf(item);
  if (item.response.format !== 'json') return <pre className="terminal-body">{text}</pre>;
  const tokens = text.split(/("(?:\\.|[^"\\])*"\s*:|"(?:\\.|[^"\\])*"|\btrue\b|\bfalse\b|\bnull\b|-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)/g);
  return <pre className="terminal-body">{tokens.map((token, index) => {
    const type = /^".*:\s*$/.test(token) ? 'key' : token.startsWith('"') ? 'string' : /^(true|false)$/.test(token) ? 'boolean' : token === 'null' ? 'null' : /^-?\d/.test(token) ? 'number' : '';
    return type ? <span className={`json-${type}`} key={index}>{token}</span> : token;
  })}</pre>;
}

export default function TerminalOutput({ run }) {
  const lines = loginLines(run.result?.login);
  return (
    <article className="terminal-run" aria-label={`Execução ${run.id}`}>
      <p className="terminal-command"><span>~ $</span> login {run.androidId}</p>
      {run.state === 'running' && <p className="terminal-muted" role="status">Executando criação e login…</p>}
      {responsesOf(run).map((item, index) => <section className="terminal-response" key={index} aria-label={`Resposta ${index + 1}`}>
        <p className="terminal-request">{responseTitle(item, index)}</p>
        <p className={item.state === 'failed' || item.upstream.status >= 400 ? 'terminal-error' : item.state === 'warning' || item.upstream.status >= 300 ? 'terminal-warning' : 'terminal-muted'}>{responseStatus(item)}</p>
        <JsonBody item={item} />
      </section>)}
      {run.error && <p className="terminal-error" role="alert">[erro] {run.error}</p>}
      {lines.length > 0 && <div className="terminal-summary" role="status">{lines.map((line, index) => <p key={index} className={line.startsWith('[erro]') ? 'terminal-error' : line.startsWith('[login]') ? run.result.login.state === 'completed' ? 'terminal-success' : 'terminal-warning' : ''}>{line}</p>)}</div>}
    </article>
  );
}
