import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from '../src/App.jsx';

const ID = 'a1b2c3d4e5f67890';
const response = (raw, status = 200, format = 'json') => ({
  request: { cid: 'test-cid', appsFlyerId: 'test-appsflyer', method: 'POST' },
  upstream: { status, durationMs: 150 },
  response: { format, raw },
});
let fetchMock;
beforeEach(() => {
  window.matchMedia = vi.fn().mockReturnValue({ matches: false });
  fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ status: 'ok' }) });
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

async function execute() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText(/Android ID/), ID);
  await user.click(screen.getByRole('button', { name: /Executar login/ }));
  return user;
}

describe('Device console', () => {
  it('starts without fake response data and prevents invalid IDs', async () => {
    render(<App />);
    expect(screen.getByText('Sua próxima resposta começa aqui')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: /Executar login/ }));
    expect(screen.getByText(/Informe um Android ID válido/)).toBeTruthy();
    expect(fetchMock.mock.calls.filter(([url]) => url.startsWith('/api'))).toHaveLength(0);
  });

  it('organizes every nested field and preserves long numeric IDs', async () => {
    const raw = '{"code":0,"message":"ok","data":{"userId":123456789012345678901,"balance":12.50,"tags":["a","b"],"empty":null}}';
    fetchMock.mockImplementation(async (url) => ({ ok: true, json: async () => url === '/healthz' ? { status: 'ok' } : response(raw) }));
    render(<App />);
    const user = await execute();
    expect(await screen.findByText('123456789012345678901')).toBeTruthy();
    expect(screen.getByText('12.50')).toBeTruthy();
    expect(screen.getByText('Saldo')).toBeTruthy();
    expect(screen.getByText('Nulo')).toBeTruthy();
    expect(screen.getByText('a')).toBeTruthy();
    expect(screen.getByText('b')).toBeTruthy();
    expect(fetchMock.mock.calls.find(([url]) => url === '/api/anonymous-login')[1].body).toBe(JSON.stringify({ androidId: ID }));
    await user.click(screen.getByRole('tab', { name: 'JSON original' }));
    expect(screen.getByText(raw)).toBeTruthy();
  });

  it('shows HTML upstream errors as safe text with their real HTTP status', async () => {
    const raw = '<script>window.injected=true</script><h1>Denied</h1>';
    fetchMock.mockImplementation(async (url) => ({ ok: true, json: async () => url === '/healthz' ? { status: 'ok' } : response(raw, 403, 'text') }));
    const { container } = render(<App />);
    await execute();
    expect(await screen.findByText('HTTP 403')).toBeTruthy();
    expect(screen.getByText(raw)).toBeTruthy();
    expect(container.querySelector('script')).toBeNull();
    expect(window.injected).toBeUndefined();
  });

  it('does not hide the original body when strict JSON parsing fails', async () => {
    const raw = '{"code":0,"code":1}';
    fetchMock.mockImplementation(async (url) => ({ ok: true, json: async () => url === '/healthz' ? { status: 'ok' } : response(raw) }));
    render(<App />);
    await execute();
    expect(await screen.findByText(raw)).toBeTruthy();
  });

  it('reports server errors and re-enables the form', async () => {
    fetchMock.mockImplementation(async (url) => url === '/healthz' ? { ok: true, json: async () => ({ status: 'ok' }) } : { ok: false, status: 504, json: async () => ({ error: 'Tempo esgotado.' }) });
    render(<App />);
    await execute();
    expect(await screen.findByText('Tempo esgotado.')).toBeTruthy();
    expect(screen.getByRole('button', { name: /Executar login/ }).disabled).toBe(false);
  });

  it('prevents duplicate submissions while a request is pending', async () => {
    let resolve;
    fetchMock.mockImplementation((url) => url === '/healthz' ? Promise.resolve({ ok: true, json: async () => ({ status: 'ok' }) }) : new Promise((r) => { resolve = r; }));
    const { container } = render(<App />);
    await execute();
    fireEvent.submit(container.querySelector('form'));
    expect(fetchMock.mock.calls.filter(([url]) => url === '/api/anonymous-login')).toHaveLength(1);
    resolve({ ok: true, json: async () => response('{"message":"done"}') });
    expect(await screen.findByText('done')).toBeTruthy();
  });

  it('copies the exact upstream text', async () => {
    const raw = '{ "message": "preserve spaces" }';
    fetchMock.mockImplementation(async (url) => ({ ok: true, json: async () => url === '/healthz' ? { status: 'ok' } : response(raw) }));
    render(<App />);
    const user = await execute();
    await screen.findByText('preserve spaces');
    const writeText = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue();
    await user.click(screen.getByRole('button', { name: 'Copiar resposta' }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(raw));
  });

  it('shows the login status and lets the user inspect each response', async () => {
    const data = response('{"code":200,"data":{"accessToken":"creation-token"}}');
    data.login = {
      state: 'completed', userId: 'new-user', error: null,
      summary: { wallet: { cashBalance: '12.50', currency: 'BRL' } },
      steps: [{ ...response('{"code":200,"data":{"cashBalance":12.50}}'), name: 'saldo', label: 'Consultar saldo', state: 'completed' }],
    };
    fetchMock.mockImplementation(async (url) => ({ ok: true, json: async () => url === '/healthz' ? { status: 'ok' } : data }));
    render(<App />);
    const user = await execute();
    expect(await screen.findByText('Login concluído')).toBeTruthy();
    expect(screen.getByText('new-user')).toBeTruthy();
    expect(screen.getByText('Saldo retornado pela API')).toBeTruthy();
    expect(screen.queryByText('creation-token')).toBeNull();
    await user.selectOptions(screen.getByLabelText('Resposta da etapa'), '0');
    expect(screen.getByText('creation-token')).toBeTruthy();
    await user.selectOptions(screen.getByLabelText('Resposta da etapa'), '1');
    const writeText = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue();
    await user.click(screen.getByRole('button', { name: 'Copiar resposta' }));
    expect(writeText).toHaveBeenCalledWith(data.login.steps[0].response.raw);
  });

  it('preserves the creation response when SDK configuration is missing', async () => {
    const data = response('{"message":"created-session"}');
    data.login = { state: 'configuration_required', userId: 'new-user', steps: [], error: 'Configure os dados reais do SDK no Railway.' };
    fetchMock.mockImplementation(async (url) => ({ ok: true, json: async () => url === '/healthz' ? { status: 'ok' } : data }));
    render(<App />);
    await execute();
    expect(await screen.findByText('Login aguardando configuração')).toBeTruthy();
    expect(screen.getByText('created-session')).toBeTruthy();
    expect(screen.queryByText('Login concluído')).toBeNull();
  });

  it('reports a failed step without inventing an HTTP status', async () => {
    const step = response('', null, 'text');
    const data = response('{"message":"created"}');
    data.login = { state: 'failed', userId: 'new-user', error: 'Falha de conexão.', steps: [{ ...step, label: 'Validar usuário', name: 'membro', state: 'failed' }] };
    fetchMock.mockImplementation(async (url) => ({ ok: true, json: async () => url === '/healthz' ? { status: 'ok' } : data }));
    render(<App />);
    await execute();
    expect(await screen.findByText('Login interrompido')).toBeTruthy();
    expect(screen.getByText('Sem resposta HTTP')).toBeTruthy();
    expect(screen.getByText('(resposta vazia)')).toBeTruthy();
  });
});
