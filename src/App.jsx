import React, { useEffect, useRef, useState } from 'react';
import { ArrowDownToLine, ArrowRight, Braces, Check, ChevronRight, CircleAlert, Code2, Copy, Fingerprint, Layers2, LoaderCircle, LockKeyhole, Radio, ShieldCheck, Smartphone, Sparkles, Terminal, X } from 'lucide-react';
import { parse } from 'lossless-json';
import ResponseView from './ResponseView.jsx';
import LoginStatus from './LoginStatus.jsx';

const INVALID = new Set(['0123456789abcdef', '0000000000000000', '9774d56d682e549c']);
const validId = (id) => /^[0-9a-f]{16}$/.test(id) && !INVALID.has(id);

export default function App() {
  const [androidId, setAndroidId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [view, setView] = useState('organized');
  const [selectedStep, setSelectedStep] = useState(0);
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState('');
  const [backend, setBackend] = useState('checking');
  const [elapsed, setElapsed] = useState(0);
  const [showFlow, setShowFlow] = useState(false);
  const inFlight = useRef(false);
  const copyTimer = useRef(null);
  const resultRef = useRef(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch('/healthz', { signal: controller.signal }).then(async (r) => {
      const data = await r.json();
      setBackend(r.ok && data.status === 'ok' ? 'online' : 'offline');
    }).catch(() => { if (!controller.signal.aborted) setBackend('offline'); });
    return () => { controller.abort(); clearTimeout(copyTimer.current); };
  }, []);

  useEffect(() => {
    if (!busy) return;
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [busy]);

  async function submit(event) {
    event.preventDefault();
    if (inFlight.current) return;
    const id = androidId.trim().toLowerCase();
    if (!validId(id)) {
      setError('Informe um Android ID válido com 16 caracteres hexadecimais (0–9, a–f).');
      return;
    }
    inFlight.current = true;
    setAndroidId(id);
    setError(''); setResult(null); setCopied(false); setCopyError(''); setElapsed(0); setBusy(true);
    try {
      const response = await fetch('/api/anonymous-login', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ androidId: id }),
      });
      let data;
      try { data = await response.json(); } catch { throw new Error(`O servidor retornou HTTP ${response.status} sem uma resposta JSON válida.`); }
      if (!response.ok) throw new Error(data.error || `Falha no servidor (HTTP ${response.status}).`);
      if (!data.response || !data.upstream || !data.request || typeof data.response.raw !== 'string') throw new Error('A resposta do servidor está incompleta.');
      // Every step uses its original text so long numeric IDs retain all digits.
      for (const item of [data, ...(data.login?.steps || [])]) {
        if (item.response.format === 'json') {
          try { item.parsed = parse(item.response.raw); }
          catch { item.response.format = 'text'; }
        }
      }
      setResult(data); setView('organized');
      setSelectedStep(data.login?.steps.length || 0);
      setBackend('online');
      if (window.matchMedia('(max-width: 900px)').matches) resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (exc) {
      setError(exc.message || 'Não foi possível concluir a requisição.');
    } finally {
      inFlight.current = false; setBusy(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(current.response.raw);
      setCopied(true); setCopyError(''); clearTimeout(copyTimer.current);
      copyTimer.current = setTimeout(() => setCopied(false), 2000);
    } catch { setCopyError('Não foi possível copiar. Selecione o conteúdo na aba JSON original.'); }
  }

  function download() {
    const json = current.response.format === 'json';
    const blob = new Blob([current.response.raw], { type: json ? 'application/json;charset=utf-8' : 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url; link.download = `mojoreels-${current.name || 'anonymouslogin'}.${json ? 'json' : 'txt'}`;
    link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const responses = result ? [{ ...result, label: 'Login anônimo / criação' }, ...(result.login?.steps || [])] : [];
  const current = responses[selectedStep] || result;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/" aria-label="MojoReels início"><span className="brand-icon"><Layers2 size={24} strokeWidth={2.2} /></span><span>Mojo<span className="brand-light">Reels</span><small>WORKSPACE</small></span></a>
        <div className="sidebar-section">SEU CONSOLE</div>
        <a className="nav-item active" href="#consulta"><Terminal size={18} /><span>Consulta de dispositivo</span><ChevronRight size={15} /></a>
        <button className={`nav-item ${showFlow ? 'expanded' : ''}`} onClick={() => setShowFlow(!showFlow)} aria-expanded={showFlow} aria-controls="flow-guide"><Code2 size={18} /><span>Como funciona</span><ChevronRight size={15} /></button>
        {showFlow && <div className="flow-guide" id="flow-guide"><p>1. Informe seu Android ID.</p><p>2. O servidor executa o login anônimo.</p><p>3. O token retornado é usado no login da mesma conta.</p><p>4. Confira as respostas de cada etapa.</p></div>}
        <div className="sidebar-bottom"><div className="server-mark"><span className={`status-dot ${backend}`} /><span>{backend === 'online' ? 'Servidor conectado' : backend === 'offline' ? 'Servidor indisponível' : 'Conectando ao servidor'}</span></div><p>MojoReels Console <span>v1.0</span></p></div>
      </aside>

      <div className="main-shell">
        <header className="topbar"><div className="breadcrumb"><span>Workspace</span><ChevronRight size={14} /><strong>Console de API</strong></div><div className="environment"><span className="tiny-dot" />Criação + login</div><span className="profile-mark">M</span></header>
        <main id="consulta">
          <section className="page-intro"><div><div className="eyebrow"><span />CONEXÃO DIRETA COM A API</div><h1>Um ID. Sua resposta.</h1><p>Crie a sessão e entre na mesma conta automaticamente.<br className="desktop-break" /> Acompanhe a resposta de cada etapa do login.</p></div><div className="intro-art" aria-hidden="true"><div className="orbit orbit-one" /><div className="orbit orbit-two" /><div className="art-phone"><Smartphone size={37} strokeWidth={1.5} /><span className="phone-scan" /></div><span className="art-badge"><Braces size={18} /></span><span className="art-spark"><Sparkles size={17} /></span></div></section>

          <div className="workspace-grid">
            <section className="input-column">
              <div className="card request-card"><div className="card-heading"><span className="icon-tile"><Fingerprint size={20} /></span><div><h2>Seu dispositivo</h2><p>O ponto de partida da consulta</p></div><span className="step-tag">01</span></div>
                <form onSubmit={submit} noValidate>
                  <label htmlFor="android-id">Android ID <span>OBRIGATÓRIO</span></label>
                  <div className={`input-wrap ${error ? 'has-error' : ''}`}><Smartphone size={19} /><input id="android-id" value={androidId} onChange={(e) => { setAndroidId(e.target.value); if (error) setError(''); }} placeholder="Seu identificador de 16 caracteres" spellCheck="false" autoComplete="off" autoCapitalize="none" disabled={busy} aria-invalid={!!error} aria-describedby="android-help request-error" />{androidId && !busy && <button type="button" className="clear-input" title="Limpar Android ID" onClick={() => { setAndroidId(''); setError(''); }}><X size={15} /></button>}</div>
                  <p id="android-help" className="field-help">Informe o ID do dispositivo. O CID é gerado automaticamente.</p>
                  <button className="primary-button" type="submit" disabled={busy}>{busy ? <><LoaderCircle className="spin" size={18} />Executando login <span className="elapsed">{elapsed}s</span></> : <>Executar login<ArrowRight size={18} /></>}</button>
                  <div id="request-error" role="alert">{error && <div className="error-message"><CircleAlert size={17} /><span>{error}</span></div>}</div>
                </form>
                <div className="request-note"><LockKeyhole size={14} /><span>Configurações privadas ficam no servidor.</span></div>
              </div>

              <div className="endpoint-card"><div className="mini-title"><Radio size={15} /><span>ENDPOINT</span><span className="post-pill">POST</span></div><code>/api/v2/userapp/user/<strong>anonymouslogin</strong></code><div className="endpoint-host">api.mojoreels.com<ArrowRight size={13} /></div></div>

              <div className="small-note"><ShieldCheck size={19} /><div><strong>Uma execução por vez</strong><p>O login continua com os dados da conta retornada. A execução para se uma etapa for recusada pela API.</p></div></div>
            </section>

            <section className={`card result-card ${result ? 'has-result' : ''}`} ref={resultRef} aria-label="Resposta da API" aria-busy={busy}>
              <div className="result-heading"><div className="result-title"><span className="icon-tile neutral"><Braces size={20} /></span><div><h2>Resposta da API</h2><p>{result ? 'Todos os campos, sem perder os detalhes' : 'Os dados aparecem por aqui'}</p></div></div><span className={`response-state ${busy ? 'loading' : result ? 'received' : ''}`}><span />{busy ? 'Em andamento' : result ? 'Recebida' : 'Aguardando'}</span></div>
              <LoginStatus login={result?.login} />
              {responses.length > 1 && <div className="step-picker"><label htmlFor="response-step">Resposta da etapa</label><select id="response-step" value={selectedStep} onChange={(event) => { setSelectedStep(Number(event.target.value)); setCopied(false); setCopyError(''); }}>
                {responses.map((item, index) => <option value={index} key={index}>{String(index + 1).padStart(2, '0')} · {item.label}{item.state === 'failed' ? ' · falhou' : item.state === 'warning' ? ' · aviso' : ''}</option>)}
              </select></div>}
              <div className="response-tabs"><div role="tablist" aria-label="Formato da resposta"><button role="tab" id="organized-tab" aria-controls="response-panel" aria-selected={view === 'organized'} className={view === 'organized' ? 'selected' : ''} onClick={() => setView('organized')}><Layers2 size={15} />Visão organizada</button><button role="tab" id="raw-tab" aria-controls="response-panel" aria-selected={view === 'raw'} className={view === 'raw' ? 'selected' : ''} onClick={() => setView('raw')}><Code2 size={15} />JSON original</button></div><div className="response-actions"><button type="button" title={copied ? 'Resposta copiada' : 'Copiar resposta'} aria-label={copied ? 'Resposta copiada' : 'Copiar resposta'} disabled={!result} onClick={copy}>{copied ? <Check size={16} /> : <Copy size={16} />}</button><button type="button" title="Baixar resposta" aria-label="Baixar resposta" disabled={!result} onClick={download}><ArrowDownToLine size={16} /></button></div></div>
              {copyError && <p className="copy-error" role="alert">{copyError}</p>}
              <div className="response-panel" id="response-panel" role="tabpanel" aria-labelledby={view === 'organized' ? 'organized-tab' : 'raw-tab'} tabIndex={0}>
                {!result ? <div className="empty-state"><div className={`empty-visual ${busy ? 'is-loading' : ''}`}><span className="empty-orbit" /><div className="empty-icon">{busy ? <LoaderCircle size={29} className="spin" strokeWidth={1.5} /> : <Braces size={29} strokeWidth={1.5} />}</div><span className="empty-dot dot-a" /><span className="empty-dot dot-b" /></div><h3>{busy ? 'Executando o fluxo de login…' : 'Sua próxima resposta começa aqui'}</h3><p>{busy ? 'O servidor está executando a criação e o login. Aguarde as respostas das etapas.' : 'Informe o Android ID e execute o login para visualizar os dados do dispositivo.'}</p><div className="empty-hint"><span>ANDROID ID</span><ArrowRight size={13} /><span>LOGIN</span><ArrowRight size={13} /><span>RESPOSTA</span></div></div> : <>
                  <div className="response-meta"><span className={`http-status ${current.upstream.status >= 400 ? 'http-error' : current.upstream.status >= 300 ? 'http-redirect' : ''}`}><span />{current.upstream.status ? `HTTP ${current.upstream.status}` : 'Sem resposta HTTP'}</span><span>{(current.upstream.durationMs / 1000).toLocaleString('pt-BR', { maximumFractionDigits: 2 })} s</span><span className="response-type">{current.response.format === 'json' ? 'application/json' : 'texto'}</span></div>
                  {current.upstream.status >= 300 && <div className="upstream-notice"><CircleAlert size={16} />A API retornou HTTP {current.upstream.status}. Confira a resposta abaixo.</div>}
                  {view === 'organized' && current.response.format === 'json' ? <ResponseView value={current.parsed} /> : <pre className="json-output"><code>{current.response.raw || '(resposta vazia)'}</code></pre>}
                  <details className="request-details"><summary>Detalhes da requisição<ChevronRight size={14} /></summary><dl>{current.request.cid && <div><dt>CID gerado</dt><dd>{current.request.cid}</dd></div>}{current.request.appsFlyerId && <div><dt>AppsFlyer ID</dt><dd>{current.request.appsFlyerId}</dd></div>}<div><dt>Método</dt><dd>{current.request.method}</dd></div>{current.request.endpoint && <div><dt>Endpoint</dt><dd>{current.request.endpoint}</dd></div>}</dl></details>
                </>}
              </div>
              <div className="result-footer"><span className={`status-dot ${result ? 'online' : ''}`} /><span>{result ? 'Conteúdo retornado pela API. O status HTTP não confirma o sucesso do login.' : 'A resposta completa fica disponível após a execução.'}</span></div>
            </section>
          </div>
          <footer className="page-footer"><span>MojoReels <span className="footer-dot">·</span> Console de dispositivo</span><span><LockKeyhole size={12} />Sem armazenamento de respostas</span></footer>
        </main>
      </div>
    </div>
  );
}
