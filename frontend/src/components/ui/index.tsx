// Shared UI component library for DevPilot AI
import { ReactNode, forwardRef, InputHTMLAttributes, ButtonHTMLAttributes } from 'react'
import { cn } from '@/utils'

// ─── Button ────────────────────────────────────────────────────────────────
interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'outline'
  size?: 'sm' | 'md' | 'lg'
  loading?: boolean
  children: ReactNode
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ variant = 'primary', size = 'md', loading, children, className, disabled, ...props }, ref) => {
    const base = 'inline-flex items-center justify-center gap-2 font-medium rounded-lg transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#3B82F6] disabled:opacity-50 disabled:cursor-not-allowed'
    const variants = {
      primary: 'bg-[#3B82F6] text-white hover:bg-[#2563EB] active:bg-[#1D4ED8]',
      secondary: 'bg-[#27272A] text-[#FAFAFA] hover:bg-[#3F3F46]',
      ghost: 'text-[#A1A1AA] hover:text-[#FAFAFA] hover:bg-[#27272A]',
      danger: 'bg-[#EF4444] text-white hover:bg-[#DC2626]',
      outline: 'border border-[#3F3F46] text-[#FAFAFA] hover:bg-[#27272A]',
    }
    const sizes = { sm: 'text-xs px-3 py-1.5', md: 'text-sm px-4 py-2', lg: 'text-base px-6 py-3' }
    return (
      <button
        ref={ref}
        className={cn(base, variants[variant], sizes[size], className)}
        disabled={disabled || loading}
        {...props}
      >
        {loading && (
          <svg className="w-4 h-4 animate-spin" viewBox="0 0 24 24" fill="none">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
          </svg>
        )}
        {children}
      </button>
    )
  }
)
Button.displayName = 'Button'

// ─── Input ─────────────────────────────────────────────────────────────────
interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string
  error?: string
  helperText?: string
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ label, error, helperText, className, ...props }, ref) => (
    <div className="flex flex-col gap-1">
      {label && <label className="text-xs font-medium text-[#A1A1AA]">{label}</label>}
      <input
        ref={ref}
        className={cn(
          'w-full bg-[#18181B] border rounded-lg px-3 py-2 text-sm text-[#FAFAFA] placeholder-[#52525B] outline-none transition-colors',
          error ? 'border-[#EF4444] focus:border-[#EF4444]' : 'border-[#3F3F46] focus:border-[#3B82F6]',
          className
        )}
        {...props}
      />
      {error && <p className="text-xs text-[#EF4444]">{error}</p>}
      {helperText && !error && <p className="text-xs text-[#71717A]">{helperText}</p>}
    </div>
  )
)
Input.displayName = 'Input'

// ─── Card ──────────────────────────────────────────────────────────────────
interface CardProps { children: ReactNode; className?: string; onClick?: () => void }
export const Card = ({ children, className, onClick }: CardProps) => (
  <div
    onClick={onClick}
    className={cn(
      'bg-[#111114] border border-[#27272A] rounded-xl',
      onClick && 'cursor-pointer hover:border-[#3F3F46] transition-colors',
      className
    )}
  >
    {children}
  </div>
)

// ─── Badge ─────────────────────────────────────────────────────────────────
type BadgeVariant = 'default' | 'critical' | 'high' | 'medium' | 'low' | 'info' | 'success' | 'warning'
interface BadgeProps { variant?: BadgeVariant; children: ReactNode; className?: string }
const badgeStyles: Record<BadgeVariant, string> = {
  default: 'bg-[#27272A] text-[#A1A1AA]',
  critical: 'bg-[#EF4444]/15 text-[#EF4444] border border-[#EF4444]/30',
  high: 'bg-[#F97316]/15 text-[#F97316] border border-[#F97316]/30',
  medium: 'bg-[#F59E0B]/15 text-[#F59E0B] border border-[#F59E0B]/30',
  low: 'bg-[#3B82F6]/15 text-[#3B82F6] border border-[#3B82F6]/30',
  info: 'bg-[#6366F1]/15 text-[#6366F1] border border-[#6366F1]/30',
  success: 'bg-[#22C55E]/15 text-[#22C55E] border border-[#22C55E]/30',
  warning: 'bg-[#F59E0B]/15 text-[#F59E0B] border border-[#F59E0B]/30',
}
export const Badge = ({ variant = 'default', children, className }: BadgeProps) => (
  <span className={cn('inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium', badgeStyles[variant], className)}>
    {children}
  </span>
)

// ─── Alert ─────────────────────────────────────────────────────────────────
interface AlertProps { type?: 'error' | 'warning' | 'success' | 'info'; children: ReactNode; className?: string }
const alertStyles = {
  error: 'bg-[#EF4444]/10 border-[#EF4444]/30 text-[#EF4444]',
  warning: 'bg-[#F59E0B]/10 border-[#F59E0B]/30 text-[#F59E0B]',
  success: 'bg-[#22C55E]/10 border-[#22C55E]/30 text-[#22C55E]',
  info: 'bg-[#3B82F6]/10 border-[#3B82F6]/30 text-[#A1A1AA]',
}
export const Alert = ({ type = 'info', children, className }: AlertProps) => (
  <div className={cn('border rounded-lg px-4 py-3 text-sm', alertStyles[type], className)}>{children}</div>
)

// ─── Skeleton ──────────────────────────────────────────────────────────────
export const Skeleton = ({ className }: { className?: string }) => (
  <div className={cn('animate-pulse bg-[#27272A] rounded-lg', className)} />
)

// ─── EmptyState ────────────────────────────────────────────────────────────
interface EmptyStateProps { icon?: ReactNode; title: string; description?: string; action?: ReactNode }
export const EmptyState = ({ icon, title, description, action }: EmptyStateProps) => (
  <div className="flex flex-col items-center justify-center gap-4 py-16 text-center">
    {icon && <div className="w-12 h-12 rounded-full bg-[#27272A] flex items-center justify-center text-[#71717A]">{icon}</div>}
    <div>
      <p className="text-sm font-medium text-[#FAFAFA]">{title}</p>
      {description && <p className="text-xs text-[#71717A] mt-1 max-w-sm">{description}</p>}
    </div>
    {action}
  </div>
)

// ─── Spinner ───────────────────────────────────────────────────────────────
export const Spinner = ({ size = 'md', className }: { size?: 'sm' | 'md' | 'lg'; className?: string }) => {
  const s = { sm: 'w-4 h-4', md: 'w-6 h-6', lg: 'w-8 h-8' }
  return (
    <svg className={cn('animate-spin text-[#3B82F6]', s[size], className)} viewBox="0 0 24 24" fill="none">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
    </svg>
  )
}

// ─── Select ────────────────────────────────────────────────────────────────
interface SelectOption { value: string; label: string }
interface SelectProps { label?: string; options: SelectOption[]; value: string; onChange: (v: string) => void; className?: string }
export const Select = ({ label, options, value, onChange, className }: SelectProps) => (
  <div className="flex flex-col gap-1">
    {label && <label className="text-xs font-medium text-[#A1A1AA]">{label}</label>}
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className={cn('w-full bg-[#18181B] border border-[#3F3F46] rounded-lg px-3 py-2 text-sm text-[#FAFAFA] outline-none focus:border-[#3B82F6]', className)}
    >
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  </div>
)

// ─── Tabs ──────────────────────────────────────────────────────────────────
interface Tab { id: string; label: string; icon?: ReactNode }
interface TabsProps { tabs: Tab[]; active: string; onChange: (id: string) => void }
export const Tabs = ({ tabs, active, onChange }: TabsProps) => (
  <div className="flex gap-1 p-1 bg-[#18181B] rounded-lg border border-[#27272A]">
    {tabs.map((tab) => (
      <button
        key={tab.id}
        onClick={() => onChange(tab.id)}
        className={cn(
          'flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-all',
          active === tab.id ? 'bg-[#27272A] text-[#FAFAFA]' : 'text-[#71717A] hover:text-[#A1A1AA]'
        )}
      >
        {tab.icon}
        {tab.label}
      </button>
    ))}
  </div>
)

// ─── SeverityBadge ─────────────────────────────────────────────────────────
const severityMap: Record<string, BadgeVariant> = {
  critical: 'critical', high: 'high', medium: 'medium', low: 'low', informational: 'info',
}
export const SeverityBadge = ({ severity }: { severity: string }) => (
  <Badge variant={severityMap[severity?.toLowerCase()] ?? 'default'}>{severity}</Badge>
)

// ─── PageHeader ────────────────────────────────────────────────────────────
interface PageHeaderProps { title: string; description?: string; actions?: ReactNode }
export const PageHeader = ({ title, description, actions }: PageHeaderProps) => (
  <div className="flex items-center justify-between gap-4 mb-6">
    <div>
      <h1 className="text-xl font-bold text-[#FAFAFA]">{title}</h1>
      {description && <p className="text-sm text-[#71717A] mt-0.5">{description}</p>}
    </div>
    {actions && <div className="flex items-center gap-2">{actions}</div>}
  </div>
)

// ─── CodeBlock ─────────────────────────────────────────────────────────────
export const CodeBlock = ({ code, language = 'text' }: { code: string; language?: string }) => {
  const copy = () => navigator.clipboard.writeText(code).catch(() => {})
  return (
    <div className="relative group">
      <pre className="bg-[#0D0D0F] border border-[#27272A] rounded-lg p-4 overflow-x-auto text-xs font-mono text-[#D4D4D8]">
        <code>{code}</code>
      </pre>
      <button
        onClick={copy}
        className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 transition-opacity text-[#71717A] hover:text-[#FAFAFA] bg-[#27272A] rounded px-2 py-1 text-xs"
      >
        Copy
      </button>
    </div>
  )
}
