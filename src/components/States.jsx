import React from 'react';
import { Icon, Lamp } from '../icons.jsx';

export function LoadingState({ label = 'Открываем пульт' }) {
  return (
    <div className="state-page">
      <div className="state-mark"><span>А</span><i /></div>
      <span className="kicker">{label}</span>
      <div className="state-dots"><i /><i /><i /></div>
    </div>
  );
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="state-page state-page--error">
      <div className="state-mark"><span>А</span><i /></div>
      <span className="kicker">Нет связи с ядром</span>
      <h2>API не отвечает</h2>
      <p>{message}</p>
      {onRetry && <button type="button" className="btn btn-ghost" onClick={onRetry}><Icon name="refresh" size={15} /> Повторить</button>}
    </div>
  );
}
