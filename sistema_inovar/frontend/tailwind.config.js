// tailwind.config.js
//
// Identidade visual "lâmpada de banqueiro": cúpula verde, metal latão e papel de livro-razão.
// As escalas gray/slate/indigo/blue são redefinidas aqui para que todas as telas, que já
// usam essas classes, herdem a mesma paleta sem precisar reescrever cada componente.
//   gray   -> grafite neutro levemente esverdeado (texto, linhas, superfícies)
//   slate  -> cúpula: verde profundo nos tons escuros (ações primárias, menu lateral)
//   indigo -> tinta verde de destaque (links e botões que antes eram azul-índigo)
//   brass  -> latão: único acento quente (item ativo, foco, rótulos de destaque)

const defaultTheme = require('tailwindcss/defaultTheme');

const grafite = {
  50: '#F6F8F7',
  100: '#EEF1EF',
  200: '#DCE2DF',
  300: '#C3CCC8',
  400: '#8E9A95',
  500: '#66736E',
  600: '#4C5854',
  700: '#3A4441',
  800: '#252E2C',
  900: '#18201E',
  950: '#0D1312',
};

const cupula = {
  50: '#F1F6F4',
  100: '#E3ECE9',
  200: '#C9D8D3',
  300: '#A5BCB5',
  400: '#76918A',
  500: '#557069',
  600: '#3A5F58',
  700: '#285049',
  800: '#194640',
  900: '#0F3B36',
  950: '#082522',
};

const tinta = {
  50: '#EEF6F3',
  100: '#D6EAE3',
  200: '#AFD4C8',
  300: '#7FB6A6',
  400: '#4F9483',
  500: '#2F7869',
  600: '#1F5E54',
  700: '#194D45',
  800: '#143E38',
  900: '#10322E',
  950: '#081C19',
};

const latao = {
  DEFAULT: '#B4893A',
  50: '#FAF5EA',
  100: '#F2E6CB',
  200: '#E5CD98',
  300: '#D4B06A',
  400: '#C49A4C',
  500: '#B4893A',
  600: '#946F2C',
  700: '#755623',
  800: '#5A421D',
  900: '#3F2F16',
};

/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: ['./src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        gray: grafite,
        slate: cupula,
        indigo: tinta,
        blue: tinta,
        brass: latao,
      },
      fontFamily: {
        sans: ['"Public Sans"', ...defaultTheme.fontFamily.sans],
      },
      boxShadow: {
        sm: '0 1px 2px 0 rgb(13 19 18 / 0.05)',
        DEFAULT: '0 1px 3px 0 rgb(13 19 18 / 0.07), 0 1px 2px -1px rgb(13 19 18 / 0.05)',
        md: '0 4px 10px -2px rgb(13 19 18 / 0.08), 0 2px 4px -2px rgb(13 19 18 / 0.05)',
        lg: '0 12px 24px -6px rgb(13 19 18 / 0.12), 0 4px 8px -4px rgb(13 19 18 / 0.06)',
        xl: '0 20px 32px -8px rgb(13 19 18 / 0.16), 0 8px 12px -6px rgb(13 19 18 / 0.08)',
        '2xl': '0 28px 56px -12px rgb(13 19 18 / 0.28)',
      },
    },
  },
  plugins: [],
};
