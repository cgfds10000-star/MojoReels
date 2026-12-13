import React from 'react';
import { isLosslessNumber } from 'lossless-json';

const labels = {
  code: 'Código', message: 'Mensagem', msg: 'Mensagem', data: 'Dados',
  user: 'Usuário', userInfo: 'Informações do usuário', userId: 'ID do usuário',
  id: 'ID', token: 'Token', accessToken: 'Token de acesso', refreshToken: 'Token de renovação',
  nickname: 'Apelido', nickName: 'Apelido', name: 'Nome', email: 'E-mail',
  avatar: 'Avatar', balance: 'Saldo', amount: 'Valor', currency: 'Moeda',
  deviceId: 'ID do dispositivo', androidId: 'Android ID', cid: 'CID',
  status: 'Status', success: 'Sucesso', isNewUser: 'Novo usuário',
  createTime: 'Data de criação', createdAt: 'Data de criação',
};

export function labelFor(key) {
  if (Object.hasOwn(labels, key)) return labels[key];
  const words = key.replace(/([a-z0-9])([A-Z])/g, '$1 $2').replace(/[_-]/g, ' ');
  return words ? words[0].toUpperCase() + words.slice(1) : 'Campo sem nome';
}

function Value({ value }) {
  if (value === null) return <span className="value-null">Nulo</span>;
  if (isLosslessNumber(value)) return <span className="value-number">{value.toString()}</span>;
  if (typeof value === 'boolean') return <span className={`value-boolean ${value ? 'is-true' : ''}`}>{value ? 'true' : 'false'}</span>;
  if (value === '') return <span className="value-null">String vazia</span>;
  return <span className="field-value">{String(value)}</span>;
}

function Field({ name, value, depth }) {
  const nested = value !== null && typeof value === 'object' && !isLosslessNumber(value);
  if (!nested) return (
    <div className="response-field">
      <div className="field-label"><span>{labelFor(name)}</span><code>{name}</code></div>
      <Value value={value} />
    </div>
  );
  const entries = Array.isArray(value) ? value.map((v, i) => [String(i), v]) : Object.entries(value);
  return (
    <details className="response-group" open={depth < 2}>
      <summary><span>{labelFor(name)}<code>{name}</code></span><span className="field-count">{entries.length} {Array.isArray(value) ? 'itens' : 'campos'}<span className="detail-chevron">⌄</span></span></summary>
      {entries.length > 0 ? <div className="response-fields">{entries.map(([key, child]) => <Field key={key} name={key} value={child} depth={depth + 1} />)}</div> : <div className="empty-object">{Array.isArray(value) ? 'Lista vazia' : 'Objeto vazio'}</div>}
    </details>
  );
}

export default function ResponseView({ value }) {
  if (value !== null && typeof value === 'object' && !isLosslessNumber(value)) {
    const entries = Array.isArray(value) ? value.map((v, i) => [String(i), v]) : Object.entries(value);
    return entries.length ? <div className="structured-response">{entries.map(([key, child]) => <Field key={key} name={key} value={child} depth={0} />)}</div> : <p className="empty-object">A API retornou {Array.isArray(value) ? 'uma lista vazia' : 'um objeto vazio'}.</p>;
  }
  return <div className="single-value"><Value value={value} /></div>;
}
