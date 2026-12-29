import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { invoke } from '@tauri-apps/api/core';
import './style.css';

function App() {
  const zh = navigator.language.toLowerCase().startsWith('zh');
  const [error, setError] = useState(false);
  async function start() {
    setError(false);
    try {
      const endpoint = await invoke<string>('start_backend');
      const url = new URL(endpoint);
      if (url.protocol !== 'http:' || url.hostname !== 'localhost' || !url.port) throw new Error('Invalid local endpoint');
      window.location.replace(url.href);
    } catch { setError(true); }
  }
  useEffect(() => { void start(); }, []);
  return <main><span className="eyebrow">SELFOS</span><h1>{zh ? '你的知识，清晰一点。' : 'Your knowledge. A little clearer.'}</h1>
    <p role="status" aria-live="polite">{error ? (zh ? '本地服务未能启动。请重试，或关闭应用后重新打开。' : 'The local service could not start. Retry, or close and reopen the app.') : (zh ? '正在打开本地知识工作区…' : 'Opening your local knowledge workspace…')}</p>
    {error ? <button onClick={() => void start()}>{zh ? '重试' : 'Retry'}</button> : <div className="progress" aria-hidden="true"/>}
    <small>{zh ? '知识与配置保存在这台设备上。' : 'Knowledge and settings stay on this device.'}</small></main>;
}
createRoot(document.getElementById('root')!).render(<App/>);
