import { useState } from 'react'
import { useI18n } from '../../i18n'
import { CodeBlock } from '../../components/ui/CodeBlock'
import { Segmented } from '../../components/ui/Tabs'

type Key = 'curl' | 'python' | 'javascript'

/** Start an analysis, then ask for the result until it is finished. */
export function CodeSamples({ path, expectedType }: { path: string; expectedType?: string }) {
  const { t } = useI18n()
  const [key, setKey] = useState<Key>('curl')
  const origin = window.location.origin
  const code: Record<Key, string> = {
    curl: `# 1. Send the file. The answer contains an operation_id.
curl "${origin}${path}" \\
  -H "Authorization: Bearer $WORKBOOK_API_KEY" \\
  -F "file=@scan.jpg"${expectedType ? ` \\\n  -F "expected_type=${expectedType}"` : ''}

# 2. Ask for the result.
curl "${origin}/v1/documents/results/OPERATION_ID" \\
  -H "Authorization: Bearer $WORKBOOK_API_KEY"`,
    python: `# pip install requests
import os, time, requests

base = "${origin}"
headers = {"Authorization": f"Bearer {os.environ['WORKBOOK_API_KEY']}"}

with open("scan.jpg", "rb") as f:
    r = requests.post(
        base + "${path}",
        headers=headers,
        files={"file": f},${expectedType ? `\n        data={"expected_type": "${expectedType}"},` : ''}
    )
r.raise_for_status()

while True:
    result = requests.get(base + r.json()["result_url"], headers=headers).json()
    if result["status"] not in ("queued", "running"):
        break
    time.sleep(2)

if result["status"] == "succeeded":
    print(result["fields"])
else:  # rejected, needs_review or failed
    print(result["status"], result["reason"])`,
    javascript: `// Node 20+. Keep the key on your server, never in a web page.
import { openAsBlob } from "node:fs";

const base = "${origin}";
const headers = { Authorization: \`Bearer \${process.env.WORKBOOK_API_KEY}\` };

const form = new FormData();
form.append("file", await openAsBlob("scan.jpg"), "scan.jpg");${expectedType ? `\nform.append("expected_type", "${expectedType}");` : ''}

const started = await fetch(base + "${path}", { method: "POST", headers, body: form });
if (!started.ok) throw new Error((await started.json()).detail);
const { result_url } = await started.json();

let result;
do {
  await new Promise((r) => setTimeout(r, 2000));
  result = await (await fetch(base + result_url, { headers })).json();
} while (["queued", "running"].includes(result.status));

console.log(result.status, result.reason, result.fields);`,
  }
  return (
    <div>
      <Segmented<Key>
        value={key}
        onChange={setKey}
        items={[
          { key: 'curl', label: t.apiTab.curl },
          { key: 'python', label: 'Python' },
          { key: 'javascript', label: t.apiTab.javascript },
        ]}
      />
      <CodeBlock className="mt-3" language={key === 'curl' ? 'bash' : key} code={code[key]} />
    </div>
  )
}
