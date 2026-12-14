import React, { useEffect, useRef, useState } from 'react';
import TerminalOutput, { formatTranscript } from './TerminalOutput.jsx';

const INVALID = new Set(['0123456789abcdef', '0000000000000000', '9774d56d682e549c']);

function validResponse(value) {
  return value?.request && value?.upstream && typeof value?.response?.raw === 'string';
}

export default function App() {
  const [androidId, setAndroidId] = useState('');
  const [runs, setRuns] = useState([]);
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [notice, setNotice] = useState('');
  const [copied, setCopied] = useState(false);
  const inFlight = useRef(false);
  const sequence = useRef(0);
  const copyTimer = useRef(null);
  const input = useRef(null);
  const output = useRef(null);
  const followOutput = useRef(true);

  useEffect(() => () => clearTimeout(copyTimer.current), []);

  useEffect(() => {
    if (!busy) return;
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [busy]);

  useEffect(() => {
    if (output.current && followOutput.current) output.current.scrollTop = output.current.scrollHeight;
  }, [runs, notice]);

  async function submit(event) {
    event.preventDefault();
    if (inFlight.current) return;
    const id = androidId.trim().toLowerCase();
    if (!/^[0-9a-f]{16}$/.test(id) || INVALID.has(id)) {
      setNotice('Informe um Android ID válido com 16 caracteres hexadecimais (0–9, a–f).');
      input.current?.focus();
      return;
    }
    inFlight.current = true;
    const runId = ++sequence.current;
    followOutput.current = true;
    setRuns((current) => [...current, { id: runId, androidId: id, state: 'running' }]);
    setAndroidId(id); setNotice(''); setCopied(false); setElapsed(0); setBusy(true);
    clearTimeout(copyTimer.current);
    try {
      const response = await fetch('/api/anonymous-login', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ androidId: id }),
      });
      let data;
      try { data = await response.json(); }
      catch { throw new Error(`O servidor retornou HTTP ${response.status} sem uma resposta JSON válida.`); }
      if (!response.ok) throw new Error(data.error || `Falha no servidor (HTTP ${response.status}).`);
      if (!validResponse(data) || (data.login && !Array.isArray(data.login.steps)) || ![data, ...(data.login?.steps || [])].every(validResponse)) {
        throw new Error('A resposta do servidor está incompleta.');
      }
      setRuns((current) => current.map((run) => run.id === runId ? { ...run, state: 'finished', result: data } : run));
    } catch (error) {
      setRuns((current) => current.map((run) => run.id === runId ? { ...run, state: 'failed', error: error.message || 'Não foi possível concluir a requisição.' } : run));
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(formatTranscript(runs));
      setCopied(true); setNotice(''); clearTimeout(copyTimer.current);
      copyTimer.current = setTimeout(() => setCopied(false), 2000);
    } catch {
      setNotice('Não foi possível copiar. Selecione o texto do terminal manualmente.');
    }
  }

  function save() {
    const blob = new Blob([formatTranscript(runs)], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url; link.download = 'mojoreels-terminal.txt'; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function clear() {
    if (inFlight.current) return;
    setRuns([]); setNotice(''); setCopied(false); clearTimeout(copyTimer.current);
    followOutput.current = true;
    input.current?.focus();
  }

  return (
    <main className="terminal">
      <header className="terminal-bar">
        <h1>mojoreels</h1>
        <div className="terminal-actions">
          <button type="button" onClick={copy} disabled={!runs.length || busy} aria-label={copied ? 'Terminal copiado' : 'Copiar terminal'}>{copied ? 'Copiado' : 'Copiar'}</button>
          <button type="button" onClick={save} disabled={!runs.length || busy} aria-label="Salvar terminal">Salvar</button>
          <button type="button" onClick={clear} disabled={busy || (!runs.length && !notice)} aria-label="Limpar terminal">Limpar</button>
        </div>
      </header>

      <section className="terminal-output" aria-label="Saída do terminal" ref={output} tabIndex={0} onScroll={() => {
        const element = output.current;
        followOutput.current = element.scrollHeight - element.scrollTop - element.clientHeight < 48;
      }}>
        {!runs.length && !notice && <p className="terminal-muted">Informe o Android ID abaixo e pressione Enter.</p>}
        {runs.map((run) => <TerminalOutput key={run.id} run={run} />)}
        {notice && <p className="terminal-error" role="alert">[erro] {notice}</p>}
      </section>

      <form className="terminal-prompt" onSubmit={submit} noValidate aria-label="Executar login">
        <span className="prompt-symbol" aria-hidden="true">~ $</span>
        <span className="prompt-command" aria-hidden="true">login</span>
        <label className="sr-only" htmlFor="android-id">Android ID</label>
        <input ref={input} id="android-id" value={androidId} onChange={(event) => { setAndroidId(event.target.value); if (notice) setNotice(''); }} placeholder="Android ID" autoComplete="off" autoCapitalize="none" spellCheck="false" disabled={busy} aria-invalid={!!notice} autoFocus />
        <button className="run-button" type="submit" disabled={busy}>{busy ? `${elapsed}s` : 'Executar'}</button>
      </form>
    </main>
  );
}
