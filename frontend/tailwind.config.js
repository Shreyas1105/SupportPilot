/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        // Brand
        sidebar: '#462E25',
        primary: { DEFAULT: '#6089C9', hover: '#345A93' },
        page: '#F7ECE6',
        card: '#FFFFFF',
        ai: '#EAF1FC',
        heading: '#462E25',
        secondary: '#705F58',
        line: '#E8DAD2',
        // Ticket status colours: separate from the brand colours on purpose
        status: { critical: '#DC2626', high: '#F97316', medium: '#EAB308', low: '#2563EB', resolved: '#16A34A' },
      },
      fontFamily: {
        display: ['"Bricolage Grotesque"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        sans: ['"Instrument Sans"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        card: '0 5px 22px -10px rgba(70,46,37,0.14)',
        pop: '0 10px 30px -12px rgba(15,23,42,0.25)',
      },
    },
  },
  plugins: [],
}
