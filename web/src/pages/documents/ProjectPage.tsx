import { useParams, useSearchParams } from 'react-router-dom'
import { BrainCircuit, Code2, FlaskConical, ScanText, SlidersHorizontal, Tags, UserCheck } from 'lucide-react'
import { useI18n } from '../../i18n'
import { useApi } from '../../lib/useApi'
import type { DocProject } from '../../lib/documents'
import { Badge } from '../../components/ui/Badge'
import { ButtonLink } from '../../components/ui/Button'
import { EmptyState, ErrorState } from '../../components/ui/EmptyState'
import { PageLoader } from '../../components/ui/Spinner'
import { Tabs } from '../../components/ui/Tabs'
import { useCrumb } from '../../components/layout/crumbs'
import { ClassifyLabelTab } from './ClassifyLabelTab'
import { DocumentApiTab } from './DocumentApiTab'
import { ExtractLabelTab } from './ExtractLabelTab'
import { ModelsTab } from './ModelsTab'
import { ReviewTab } from './ReviewTab'
import { SettingsTab } from './SettingsTab'
import { TestTab } from './TestTab'
import { NotLinkedBanner } from './shared'

type TabKey = 'label' | 'models' | 'test' | 'review' | 'api' | 'settings'

export function ProjectPage() {
  const { id = '' } = useParams()
  const { t } = useI18n()
  const [params, setParams] = useSearchParams()
  const { data: project, loading, error, errorStatus, reload, setData } = useApi<DocProject>(
    `/api/documents/projects/${id}`,
  )
  useCrumb(project?.name)

  if (loading && !project) return <PageLoader />
  if (error && !project) {
    return errorStatus === 404 || errorStatus === 422 ? (
      <EmptyState
        icon={<ScanText />}
        title={t.documents.notFound}
        action={
          <ButtonLink to="/documents" variant="secondary">
            {t.common.back}
          </ButtonLink>
        }
      />
    ) : (
      <ErrorState message={error} onRetry={reload} retryLabel={t.common.retry} />
    )
  }
  if (!project) return null

  const classifies = project.kind === 'classification'
  const items: { key: TabKey; label: React.ReactNode; icon: React.ReactNode }[] = [
    { key: 'label', label: t.documents.tabs.label, icon: <Tags /> },
    { key: 'models', label: t.documents.tabs.models, icon: <BrainCircuit /> },
    { key: 'test', label: t.documents.tabs.test, icon: <FlaskConical /> },
    ...(classifies
      ? [
          {
            key: 'review' as const,
            label: project.review_count ? `${t.documents.tabs.review} (${project.review_count})` : t.documents.tabs.review,
            icon: <UserCheck />,
          },
        ]
      : []),
    { key: 'api', label: t.documents.tabs.api, icon: <Code2 /> },
    { key: 'settings', label: t.documents.tabs.settings, icon: <SlidersHorizontal /> },
  ]
  const tab = items.find((i) => i.key === params.get('tab'))?.key ?? 'label'
  const setTab = (key: TabKey) => setParams({ tab: key }, { replace: true })

  return (
    <div>
      <div className="mb-5">
        <h1 className="truncate text-[20px] leading-7 font-semibold text-fg" dir="auto">
          {project.name}
        </h1>
        <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[12.5px] text-muted">
          <Badge>{t.documents.kinds[project.kind]}</Badge>
          {project.active_model ? (
            <Badge tone="success" dot>
              <bdi dir="ltr">{project.active_model}</bdi>
            </Badge>
          ) : (
            <Badge>{t.documents.noModelInUse}</Badge>
          )}
          {project.description && (
            <span className="max-w-xl truncate" dir="auto">
              {project.description}
            </span>
          )}
        </div>
      </div>
      <Tabs<TabKey> className="mb-5" value={tab} onChange={setTab} items={items} />
      {tab !== 'settings' && <NotLinkedBanner project={project} onLink={() => setTab('settings')} />}
      {tab === 'label' && (classifies ? <ClassifyLabelTab project={project} /> : <ExtractLabelTab project={project} />)}
      {tab === 'models' && <ModelsTab project={project} onChanged={reload} />}
      {tab === 'test' && <TestTab project={project} onTrain={() => setTab('models')} />}
      {tab === 'review' && <ReviewTab project={project} onChanged={reload} />}
      {tab === 'api' && <DocumentApiTab project={project} />}
      {tab === 'settings' && <SettingsTab project={project} onSaved={setData} />}
    </div>
  )
}
