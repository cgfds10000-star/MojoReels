import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from '../src/App.jsx';

const ID = 'a1b2c3d4e5f67890';
const response = (raw, status = 200, format = 'json') => ({
  request: { cid: 'test-cid', appsFlyerId: 'test-appsflyer', method: 'POST', endpoint: 'https://api.mojoreels.com/api/v2/userapp/user/anonymouslogin' },
  upstream: { status, durationMs: 150 },
  response: { format, raw },
});
let fetchMock;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function mockResponse(data) {
  fetchMock.mockResolvedValue({ ok: true, json: async () => data });
}

async function execute() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText('Android ID'), ID);
  await user.click(screen.getByRole('button', { name: 'Executar', exact: true }));
  return user;
}

describe('MojoReels terminal', () => {
  it('starts empty and rejects invalid IDs before calling the API', async () => {
    render(<App />);
    expect(screen.getByText('Informe o Android ID abaixo e pressione Enter.')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: 'Executar', exact: true }));
    expect(screen.getByRole('alert').textContent).toContain('Informe um Android ID válido');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('shows complete indented JSON without rounding IDs or decimals', async () => {
    mockResponse(response('{"code":200,"data":{"userId":123456789012345678901,"balance":12.50,"tags":["a","b"],"empty":null}}'));
    const { container } = render(<App />);
    await execute();
    await screen.findByText('123456789012345678901');
    const text = container.querySelector('pre').textContent;
    expect(text).toContain('"userId": 123456789012345678901');
    expect(text).toContain('"balance": 12.50');
    expect(text).toContain('"tags": [\n      "a",\n      "b"\n    ]');
    expect(text).toContain('"empty": null');
    expect(fetchMock).toHaveBeenCalledWith('/api/anonymous-login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ androidId: ID }),
    });
  });

  it('shows upstream HTML errors as safe text', async () => {
    const raw = '<script>window.injected=true</script><h1>Denied</h1>';
    mockResponse(response(raw, 403, 'text'));
    const { container } = render(<App />);
    await execute();
    expect(await screen.findByText(/HTTP 403/)).toBeTruthy();
    expect(container.querySelector('pre').textContent).toBe(raw);
    expect(container.querySelector('script')).toBeNull();
    expect(window.injected).toBeUndefined();
  });

  it('keeps JSON with duplicate keys exactly as returned', async () => {
    const raw = '{"code":0,"code":1}';
    mockResponse(response(raw));
    const { container } = render(<App />);
    await execute();
    await screen.findByText(/HTTP 200/);
    expect(container.querySelector('pre').textContent).toBe(raw);
  });

  it('writes server errors into the terminal and re-enables input', async () => {
    fetchMock.mockResolvedValue({ ok: false, status: 504, json: async () => ({ error: 'Tempo esgotado.' }) });
    render(<App />);
    await execute();
    expect(await screen.findByText('[erro] Tempo esgotado.')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Executar', exact: true }).disabled).toBe(false);
    expect(screen.getByLabelText('Android ID').disabled).toBe(false);
  });

  it('prevents a duplicate request while login is running', async () => {
    let resolve;
    fetchMock.mockImplementation(() => new Promise((done) => { resolve = done; }));
    const { container } = render(<App />);
    await execute();
    fireEvent.submit(container.querySelector('form'));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('button', { name: 'Limpar terminal' }).disabled).toBe(true);
    resolve({ ok: true, json: async () => response('{"message":"done"}') });
    expect(await screen.findByText('"done"')).toBeTruthy();
  });

  it('copies the complete readable terminal output', async () => {
    mockResponse(response('{ "message": "preserve text" }'));
    render(<App />);
    const user = await execute();
    await screen.findByText('"preserve text"');
    const writeText = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue();
    await user.click(screen.getByRole('button', { name: 'Copiar terminal' }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(
      `~ $ login ${ID}\n\n[01] POST https://api.mojoreels.com/api/v2/userapp/user/anonymouslogin\nHTTP 200 · 0,15 s\n{\n  "message": "preserve text"\n}`,
    ));
  });

  it('displays creation and later responses together in order', async () => {
    const data = response('{"code":200,"data":{"accessToken":"creation-token"}}');
    data.login = {
      state: 'completed', userId: 'new-user', error: null,
      summary: { wallet: { cashBalance: '12.50', currency: 'BRL' } },
      steps: [{ ...response('{"code":200,"data":{"cashBalance":12.50}}'), name: 'saldo', state: 'completed', request: { method: 'GET', endpoint: 'https://h5.mojoreels.com/api/v1/cashapp/wallet/balance' } }],
    };
    mockResponse(data);
    const { container } = render(<App />);
    await execute();
    expect(await screen.findByText('[login] Concluído.')).toBeTruthy();
    expect(screen.getByText('[usuário] new-user')).toBeTruthy();
    expect(screen.getByText('[saldo] 12.50 BRL')).toBeTruthy();
    const text = screen.getByRole('region', { name: 'Saída do terminal' }).textContent;
    expect(text.indexOf('creation-token')).toBeLessThan(text.indexOf('cashBalance'));
    expect(container.querySelectorAll('pre')).toHaveLength(2);
  });

  it('preserves the creation output when SDK configuration is missing', async () => {
    const data = response('{"message":"created-session"}');
    data.login = { state: 'configuration_required', userId: 'new-user', steps: [], error: 'Configure os dados reais do SDK no Railway.' };
    mockResponse(data);
    render(<App />);
    await execute();
    expect(await screen.findByText('[login] Aguardando configuração.')).toBeTruthy();
    expect(screen.getByText('"created-session"')).toBeTruthy();
    expect(screen.queryByText('[login] Concluído.')).toBeNull();
  });

  it('does not invent an HTTP status for a failed connection', async () => {
    const data = response('{"message":"created"}');
    data.login = { state: 'failed', userId: 'new-user', error: 'Falha de conexão.', steps: [{ ...response('', null, 'text'), name: 'membro', state: 'failed' }] };
    mockResponse(data);
    render(<App />);
    await execute();
    expect(await screen.findByText('[login] Interrompido.')).toBeTruthy();
    expect(screen.getByText(/Sem resposta HTTP/)).toBeTruthy();
    expect(screen.getByText('(resposta vazia)')).toBeTruthy();
  });

  it('retains previous runs until the user clears the terminal', async () => {
    mockResponse(response('{"message":"first-output"}'));
    render(<App />);
    const user = await execute();
    await screen.findByText('"first-output"');
    mockResponse(response('{"message":"second-output"}'));
    await user.click(screen.getByRole('button', { name: 'Executar', exact: true }));
    await screen.findByText('"second-output"');
    expect(screen.getByText('"first-output"')).toBeTruthy();
    expect(screen.getByRole('article', { name: 'Execução 1' })).toBeTruthy();
    expect(screen.getByRole('article', { name: 'Execução 2' })).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Limpar terminal' }));
    expect(screen.queryByText('"first-output"')).toBeNull();
    expect(screen.queryByText('"second-output"')).toBeNull();
    expect(screen.getByLabelText('Android ID').value).toBe(ID);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('executes with Enter in the Android ID prompt', async () => {
    mockResponse(response('{"message":"enter-output"}'));
    render(<App />);
    await userEvent.type(screen.getByLabelText('Android ID'), `${ID}{Enter}`);
    expect(await screen.findByText('"enter-output"')).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
