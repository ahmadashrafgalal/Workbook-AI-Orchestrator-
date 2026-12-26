import { cn } from '../../lib/utils'
import { CopyButton } from './CopyButton'

/** Dark code panel with a language label and a copy button. */
export function CodeBlock({ language, code, className }: { language: string; code: string; className?: string }) {
  return (
    <div
      dir="ltr"
      className={cn('wb-code relative overflow-hidden rounded-[10px] border border-line bg-(--wb-code-bg)', className)}
    >
      <div className="flex items-center justify-between border-b border-white/10 px-4 py-2">
        <span className="font-mono text-[12px] text-zinc-400">{language}</span>
        <CopyButton value={code} variant="dark" />
      </div>
      <pre className="max-h-[560px] overflow-auto p-4 text-start font-mono text-[12.5px] leading-6 text-zinc-200">
        <code>{code}</code>
      </pre>
    </div>
  )
}
