import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App.jsx';
import './index.css';
import './styles/AgritechTheme.css';
import { installPageLifecycle } from './lib/chatWorkspace.js';

const lifecycle=installPageLifecycle();
if(import.meta.hot){
  import.meta.hot.on('vite:beforeFullReload',()=>lifecycle.record('vite-full-reload'));
  import.meta.hot.dispose(()=>lifecycle.dispose());
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
