// tailwind.config.js

const defaultTheme = require('tailwindcss/defaultTheme');
const colors = require('tailwindcss/colors');

// Cores ligadas às variáveis de marca definidas em src/index.css.
const marca = (variavel) => `rgb(var(${variavel}) / <alpha-value>)`;

/** @type {import('tailwindcss').Config} */
module.exports = {
  // A propriedade 'content' diz ao Tailwind para escanear todos os arquivos
  
  darkMode: 'class',
  // dentro de 'src' em busca de classes para gerar o CSS.
  content: [
    "./src/**/*.{js,jsx,ts,tsx}",
  ],
  theme: {
    extend: {
      // Sua configuração de fonte está correta e foi mantida.
      colors: {
        accent: marca('--brand-accent'),
        sidebar: marca('--brand-sidebar'),
        slate: {
          ...colors.slate,
          800: marca('--brand-slate-800'),
          900: marca('--brand-slate-900'),
          950: marca('--brand-slate-950'),
        },
      },
      fontFamily: {
        sans: ['Inter', ...defaultTheme.fontFamily.sans],
      },
    },
  },
  plugins: [],
};