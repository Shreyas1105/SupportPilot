import Brand from '../components/Brand.jsx'

export default function AuthShell({ title, subtitle, children, footer }) {
  return <div className="auth grid min-h-screen content-center gap-3 p-3 lg:grid-cols-2 lg:content-stretch lg:p-6">
    <aside className="flex flex-col justify-center rounded-3xl bg-sidebar p-6 text-page lg:p-14 xl:p-20">
      <div className="mb-5 h-1.5 w-14 rounded-full bg-primary" />
      <h2 className="font-display text-2xl font-bold tracking-tight lg:text-5xl lg:leading-tight">How can we help?</h2>
      <p className="mt-3 max-w-md text-sm leading-relaxed lg:mt-6 lg:text-lg">Ask the AI assistant for troubleshooting steps or open a ticket with your IT team.</p>
      <p className="mt-6 hidden max-w-md border-t border-page/20 pt-6 text-base leading-relaxed text-page/90 lg:block">Already submitted a request? Open My tickets to check its status, read replies or add more details.</p>
    </aside>
    <main className="flex items-center justify-center px-4 py-8">
      <div className="w-full max-w-[400px]">
        <Brand />
        <h1 className="mt-8 font-display text-4xl font-bold tracking-tight sm:text-5xl">{title}</h1>
        <p className="muted mt-3">{subtitle}</p>
        <div className="mt-7">{children}</div>
        <div className="mt-7 border-t border-heading/15 pt-6 text-center text-sm text-secondary">{footer}</div>
      </div>
    </main>
  </div>
}
