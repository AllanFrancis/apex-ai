/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      // interface/letra-minima-11px: o menor texto das telas (11 px na escala 100); nada abaixo disto
      fontSize: {
        min: '0.6875rem',
      },
      fontFamily: {
        sans: ['"Google Sans"', '"Segoe UI"', 'system-ui', 'sans-serif'],
      },
      colors: {
        obsidian: '#090C10',
        surface: '#10151C',
        elevated: '#151C26',
        hairline: 'rgba(255,255,255,0.065)',
        accent: {
          sky: '#38BDF8',
          emerald: '#2FD675',
          amber: '#F5B82E',
          crimson: '#EF4444',
        },
      },
    },
  },
  plugins: [],
};
