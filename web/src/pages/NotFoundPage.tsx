import { useNavigate } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { useI18n } from '../i18n'
import { EmptyState } from '../components/ui/EmptyState'
import { Button, ButtonLink } from '../components/ui/Button'

export function NotFoundPage() {
  const { t } = useI18n()
  const navigate = useNavigate()
  return (
    <EmptyState
      className="mt-6 py-20"
      icon={<span className="font-mono text-[12px] font-medium tracking-tight text-muted tabular-nums">404</span>}
      title={t.notFound.title}
      description={t.notFound.desc}
      action={
        <div className="flex flex-wrap items-center justify-center gap-2">
          <Button variant="secondary" icon={<ArrowLeft className="rtl:-scale-x-100" />} onClick={() => navigate(-1)}>
            {t.common.back}
          </Button>
          <ButtonLink to="/">{t.notFound.home}</ButtonLink>
        </div>
      }
    />
  )
}
