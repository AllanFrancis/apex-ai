/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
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
