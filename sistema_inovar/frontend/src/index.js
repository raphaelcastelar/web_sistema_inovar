import React from 'react';
import ReactDOM from 'react-dom/client';
import './index.css';
import App from './App';
import { aplicarMarca } from './brand';
import { ThemeProvider } from './context/ThemeContext'; // Importe o Provider
import reportWebVitals from './reportWebVitals';

aplicarMarca();

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(
  <React.StrictMode>
    <ThemeProvider>
      <App />
    </ThemeProvider>
  </React.StrictMode>
);

// If you want to start measuring performance in your app, pass a function
// to log results (for example: reportWebVitals(console.log))
// or send to an analytics endpoint. Learn more: https://bit.ly/CRA-vitals
reportWebVitals();
