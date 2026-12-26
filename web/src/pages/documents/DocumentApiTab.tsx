import { Code2, Link2 } from 'lucide-react'
import { useI18n } from '../../i18n'
import { useApi } from '../../lib/useApi'
import type { DocProject, DocType } from '../../lib/documents'
import { ApiKeysCard } from '../../components/ApiKeysCard'
import { Card, CardBody, CardHeader } from '../../components/ui/Card'
import { ReadonlyValue } from '../agent/ApiTab'
import { CodeSamples } from './samples'
import { base, Note } from './shared'

export function DocumentApiTab({ project }: { project: DocProject }) {
  const { t } = useI18n()
  const classifies = project.kind === 'classification'
  const types = useApi<DocType[]>(classifies ? `${base(project)}/types` : null)
  const origin = window.location.origin
  const model = project.active_model?.replace(/ v\d+$/, '') ?? 'MODEL_ID'
  const modelPath = `/v1/documents/models/${model}:analyze`
  const workflowPath = `/v1/documents/workflows/${project.slug}:analyze`

  return (
    <div className="space-y-6">
      {!project.active_model && <Note>{t.documents.api.untrained}</Note>}
      <Card>
        <CardHeader
          icon={<Link2 />}
          title={classifies ? t.documents.api.workflow : t.documents.api.model}
          description={classifies ? t.documents.api.workflowDesc : t.documents.api.modelDescExtraction}
        />
        <CardBody className="space-y-4">
          <ReadonlyValue label="POST" value={`${origin}${classifies ? workflowPath : modelPath}`} />
          {classifies && (
            <div>
              <ReadonlyValue label={`POST · ${t.documents.api.model}`} value={`${origin}${modelPath}`} />
              <p className="mt-1.5 text-[12.5px] text-muted">{t.documents.api.modelDescClassification}</p>
            </div>
          )}
          <ReadonlyValue label={`GET · ${t.documents.api.result}`} value={`${origin}/v1/documents/results/{operation_id}`} />
        </CardBody>
      </Card>
      <ApiKeysCard
        path={`${base(project)}/keys`}
        description={t.documents.api.keysDesc}
        emptyDescription={t.documents.api.noKeysDesc}
      />
      <Card>
        <CardHeader icon={<Code2 />} title={t.documents.api.samples} description={t.documents.api.samplesDesc} />
        <CardBody>
          <CodeSamples path={classifies ? workflowPath : modelPath} expectedType={types.data?.[0]?.name} />
        </CardBody>
      </Card>
    </div>
  )
}
