import { useState } from 'react'
import { Code2, Link2 } from 'lucide-react'
import { useI18n } from '../../i18n'
import type { Agent } from '../../lib/types'
import { ApiKeysCard } from '../../components/ApiKeysCard'
import { Card, CardHeader } from '../../components/ui/Card'
import { CodeBlock } from '../../components/ui/CodeBlock'
import { CopyButton } from '../../components/ui/CopyButton'
import { Segmented } from '../../components/ui/Tabs'

type SampleKey = 'curl' | 'python' | 'javascript' | 'simple'

function buildSamples(base: string, agentId: string): Record<SampleKey, string> {
  return {
    curl: `curl ${base}/chat/completions \\
  -H "Authorization: Bearer $WORKBOOK_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "model": "${agentId}",
    "messages": [{"role": "user", "content": "Hello!"}]
  }'`,
    python: `# pip install openai
import os
from openai import OpenAI

client = OpenAI(
    base_url="${base}",
    api_key=os.environ["WORKBOOK_API_KEY"],
)

response = client.chat.completions.create(
    model="${agentId}",  # optional — the key already identifies the agent
    messages=[{"role": "user", "content": "Hello!"}],
)
print(response.choices[0].message.content)

# Streaming
stream = client.chat.completions.create(
    model="${agentId}",
    messages=[{"role": "user", "content": "Summarise our leave policy."}],
    stream=True,
)
for chunk in stream:
    print(chunk.choices[0].delta.content or "", end="", flush=True)`,
    javascript: `const response = await fetch("${base}/chat/completions", {
  method: "POST",
  headers: {
    "Authorization": \`Bearer \${process.env.WORKBOOK_API_KEY}\`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    model: "${agentId}",
    messages: [{ role: "user", content: "Hello!" }],
  }),
});

const data = await response.json();
console.log(data.choices[0].message.content);`,
    simple: `# Simple chat — returns the answer with citations.
curl ${base}/chat \\
  -H "Authorization: Bearer $WORKBOOK_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"message": "Hello!"}'

# Response:
# {
#   "answer": "...",
#   "conversation_id": "...",
#   "message_id": "...",
#   "citations": [ { "filename": "...", "content": "...", "score": 0.82 } ]
# }

# Continue the same conversation:
curl ${base}/chat \\
  -H "Authorization: Bearer $WORKBOOK_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"message": "And for part-time staff?", "conversation_id": "<conversation_id>"}'`,
  }
}

export function ApiTab({ agent }: { agent: Agent }) {
  const { t } = useI18n()
  const [sample, setSample] = useState<SampleKey>('curl')

  const base = `${window.location.origin}/v1`
  const samples = buildSamples(base, agent.id)

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader icon={<Link2 className="size-4" />} title={t.apiTab.endpoint} description={t.apiTab.endpointDesc} />
        <div className="grid gap-4 p-5 md:grid-cols-2">
          <ReadonlyValue label={t.apiTab.baseUrl} value={base} />
          <ReadonlyValue label={t.apiTab.agentId} value={agent.id} />
        </div>
      </Card>

      <ApiKeysCard path={`/api/agents/${agent.id}/keys`} description={t.apiTab.keysDesc} emptyDescription={t.apiTab.noKeysDesc} />

      <Card>
        <CardHeader icon={<Code2 className="size-4" />} title={t.apiTab.samples} description={t.apiTab.samplesDesc} />
        <div className="p-5">
          <Segmented<SampleKey>
            value={sample}
            onChange={setSample}
            items={[
              { key: 'curl', label: t.apiTab.curl },
              { key: 'python', label: t.apiTab.python },
              { key: 'javascript', label: t.apiTab.javascript },
              { key: 'simple', label: t.apiTab.simple },
            ]}
          />
          <CodeBlock
            className="mt-4"
            language={sample === 'python' ? 'python' : sample === 'javascript' ? 'javascript' : 'bash'}
            code={samples[sample]}
          />
        </div>
      </Card>
    </div>
  )
}

export function ReadonlyValue({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="mb-1.5 text-[13px] font-medium text-fg">{label}</div>
      <div className="wb-code flex items-center gap-1 rounded-lg border border-line bg-surface-2 py-1 ps-3 pe-1">
        <code className="min-w-0 flex-1 truncate font-mono text-[13px] text-fg-2">{value}</code>
        <CopyButton value={value} />
      </div>
    </div>
  )
}
