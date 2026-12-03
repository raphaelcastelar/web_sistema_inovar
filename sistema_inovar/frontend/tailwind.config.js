// tailwind.config.js
//
// Identidade visual JR Diamond Contabilidade (branch de demonstração demo-jr-diamond):
// ônix do fundo do logo, azul das facetas do diamante e um brilho azul claro como acento.
// As escalas gray/slate/indigo/blue são redefinidas aqui para que todas as telas, que já
// usam essas classes, herdem a mesma paleta sem precisar reescrever cada componente.
//   gray   -> grafite frio (texto, linhas, superfícies)
//   slate  -> ônix: preto azulado nos tons escuros (ações primárias, menu lateral)
//   indigo -> azul diamante #3971B6 (links e botões)
//   brass  -> brilho: azul claro, único acento (item ativo, foco, rótulos de destaque)
//   Os nomes das constantes abaixo foram mantidos da identidade original para facilitar o diff.

const defaultTheme = require('tailwindcss/defaultTheme');

const grafite = {
  50: '#F7F8FA',
  100: '#EFF1F4',
  200: '#DFE2E8',
  300: '#C6CBD4',
  400: '#8F96A3',
  500: '#687080',
  600: '#4D5463',
  700: '#3A404C',
  800: '#262A32',
  900: '#181B21',
  950: '#0D0F13',
};

const cupula = {
  50: '#F3F5F8',
  100: '#E6EAF0',
  200: '#CDD4DF',
  300: '#A9B4C5',
  400: '#7A889E',
  500: '#5A6780',
  600: '#404B60',
  700: '#2E3647',
  800: '#1F2532',
  900: '#15181F',
  950: '#0B0D12',
};

const tinta = {
  50: '#EEF4FB',
  100: '#D8E5F5',
  200: '#B3CBEB',
  300: '#84AADC',
  400: '#5589C9',
  500: '#3971B6',
  600: '#2D5FA3',
  700: '#274F87',
  800: '#22416D',
  900: '#1D3657',
  950: '#122236',
};

const latao = {
  DEFAULT: '#3D86DB',
  50: '#EEF5FD',
  100: '#D7E8FA',
  200: '#B0D0F5',
  300: '#7FB2EC',
  400: '#5A9CE5',
  500: '#3D86DB',
  600: '#2A6CC0',
  700: '#23579A',
  800: '#1F477C',
  900: '#1B3A63',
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
        sm: '0 1px 2px 0 rgb(13 15 19 / 0.05)',
        DEFAULT: '0 1px 3px 0 rgb(13 15 19 / 0.07), 0 1px 2px -1px rgb(13 15 19 / 0.05)',
        md: '0 4px 10px -2px rgb(13 15 19 / 0.08), 0 2px 4px -2px rgb(13 15 19 / 0.05)',
        lg: '0 12px 24px -6px rgb(13 15 19 / 0.12), 0 4px 8px -4px rgb(13 15 19 / 0.06)',
        xl: '0 20px 32px -8px rgb(13 15 19 / 0.16), 0 8px 12px -6px rgb(13 15 19 / 0.08)',
        '2xl': '0 28px 56px -12px rgb(13 15 19 / 0.28)',
      },
    },
  },
  plugins: [],
};
