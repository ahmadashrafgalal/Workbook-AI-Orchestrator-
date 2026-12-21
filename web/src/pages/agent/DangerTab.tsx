import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Trash2 } from 'lucide-react'
import { useI18n } from '../../i18n'
import { api } from '../../lib/api'
import type { Agent } from '../../lib/types'
import { errorMessage, fmt } from '../../lib/utils'
import { Button } from '../../components/ui/Button'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { useToast } from '../../components/ui/Toast'

export function DangerTab({ agent }: { agent: Agent }) {
  const { t } = useI18n()
  const toast = useToast()
  const navigate = useNavigate()
  const [confirming, setConfirming] = useState(false)

  const remove = async () => {
    try {
      await api.del(`/api/agents/${agent.id}`)
      toast.success(t.danger.deleted)
      navigate('/agents', { replace: true })
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  return (
    <div className="max-w-3xl">
      <div className="rounded-[10px] border border-red-500/30 bg-surface">
        <div className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="text-[14px] font-semibold text-fg">{t.danger.title}</h3>
            <p className="mt-1 max-w-lg text-[13px] leading-relaxed text-muted">{t.danger.desc}</p>
          </div>
          <Button variant="danger" icon={<Trash2 />} onClick={() => setConfirming(true)}>
            {t.danger.button}
          </Button>
        </div>
      </div>

      <ConfirmDialog
        open={confirming}
        onClose={() => setConfirming(false)}
        onConfirm={remove}
        title={t.danger.confirmTitle}
        description={fmt(t.danger.confirmDesc, { name: agent.name })}
        confirmText={agent.name}
        confirmLabel={t.danger.button}
      />
    </div>
  )
}
