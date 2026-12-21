"""Drive the isolated docs stack (localhost:8090) and capture tutorial screenshots.

Usage: python capture.py <stage>   (stage: all | from:<step-name>)
Screenshots land in ./shots, API call outputs in ./api_*.json.
"""

import json
import os
import secrets
import string
import sys
import time
import traceback
import urllib.request
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

BASE = "http://localhost:8090"
HERE = Path(__file__).parent
SHOTS = HERE / "shots"
SHOTS.mkdir(exist_ok=True)
CREDS = HERE / "creds.json"

NAME = "Mona Adel"
EMAIL = "mona@company.local"


def creds() -> dict:
    if CREDS.exists():
        return json.loads(CREDS.read_text())
    alphabet = string.ascii_letters + string.digits
    pw = "".join(secrets.choice(alphabet) for _ in range(14)) + "#7"
    data = {"email": EMAIL, "password": pw}
    CREDS.write_text(json.dumps(data))
    return data


def shot(page: Page, name: str, *, full: bool = False, el=None) -> None:
    page.wait_for_timeout(450)
    path = SHOTS / f"{name}.png"
    if el is not None:
        el.screenshot(path=str(path))
    else:
        page.screenshot(path=str(path), full_page=full)
    print("shot", name, flush=True)


def prefs(page: Page, lang="en", theme="light") -> None:
    page.evaluate(f"localStorage.setItem('wb.lang','{lang}');localStorage.setItem('wb.theme','{theme}')")


def dialog(page: Page):
    return page.get_by_role("dialog")


def step_setup(page: Page) -> None:
    c = creds()
    page.goto(BASE + "/")
    prefs(page)
    page.goto(BASE + "/setup")
    page.wait_for_load_state("networkidle")
    shot(page, "01-setup-empty")
    page.get_by_label("Full name").fill(NAME)
    page.get_by_label("Email").fill(c["email"])
    page.get_by_label("Password", exact=True).fill(c["password"])
    page.get_by_label("Confirm password").fill(c["password"])
    shot(page, "02-setup-filled")
    page.get_by_role("button", name="Create admin account").click()
    page.wait_for_url(BASE + "/", timeout=20000)
    page.wait_for_load_state("networkidle")
    shot(page, "03-overview-empty")


def login(page: Page) -> None:
    c = creds()
    page.goto(BASE + "/")
    prefs(page)
    page.goto(BASE + "/")
    page.wait_for_load_state("networkidle")
    if "/login" in page.url:
        page.get_by_label("Email").fill(c["email"])
        page.get_by_label("Password").fill(c["password"])
        page.get_by_role("button", name="Sign in").click()
        page.wait_for_url(BASE + "/", timeout=20000)


def step_models(page: Page) -> None:
    page.goto(BASE + "/models")
    page.wait_for_load_state("networkidle")
    shot(page, "04-models")
    page.get_by_role("button", name="Test connection").first.click()
    page.wait_for_timeout(2500)
    shot(page, "05-models-tested")
    page.get_by_role("button", name="Add provider").click()
    d = dialog(page)
    d.wait_for()
    try:
        d.get_by_text("OpenAI", exact=True).first.click()
    except Exception:
        traceback.print_exc()
    shot(page, "06-add-provider")
    page.keyboard.press("Escape")
    page.wait_for_timeout(400)
    page.get_by_role("button", name="Download model").first.click()
    d = dialog(page)
    d.wait_for()
    d.get_by_placeholder("qwen2.5:7b").fill("llama3.2:3b")
    shot(page, "07-download-model")
    page.keyboard.press("Escape")
    page.wait_for_timeout(400)
    page.get_by_role("button", name="Add model").first.click()
    d = dialog(page)
    d.wait_for()
    page.wait_for_timeout(1500)
    shot(page, "08-add-model")
    page.keyboard.press("Escape")


def step_knowledge(page: Page) -> None:
    page.goto(BASE + "/knowledge")
    page.wait_for_load_state("networkidle")
    shot(page, "09-knowledge-empty")
    page.get_by_role("button", name="New knowledge base").first.click()
    d = dialog(page)
    d.wait_for()
    d.get_by_label("Name").fill("HR Policies")
    d.get_by_label("Description").fill("Leave, remote work, expenses and working hours.")
    shot(page, "10-knowledge-create")
    d.get_by_role("button", name="Create").click()
    page.wait_for_url("**/knowledge/*", timeout=20000)
    page.wait_for_load_state("networkidle")
    shot(page, "11-knowledge-detail-empty")
    page.locator("input[type=file]").first.set_input_files(
        [str(HERE / "samples" / "hr-handbook.md"), str(HERE / "samples" / "expense-limits.csv")]
    )
    page.wait_for_timeout(1500)
    shot(page, "12-knowledge-processing")
    deadline = time.time() + 240
    while time.time() < deadline:
        if page.get_by_text("Ready", exact=True).count() >= 2:
            break
        page.wait_for_timeout(3000)
    page.wait_for_timeout(1000)
    shot(page, "13-knowledge-ready")


def step_retrieval(page: Page) -> None:
    page.goto(BASE + "/knowledge")
    page.wait_for_load_state("networkidle")
    page.get_by_text("HR Policies", exact=True).first.click()
    page.wait_for_url("**/knowledge/*")
    page.wait_for_load_state("networkidle")
    page.get_by_placeholder("Ask a question…").fill("How many days can I work from home?")
    page.get_by_role("button", name="Search", exact=True).click()
    page.wait_for_timeout(8000)
    shot(page, "14-retrieval")


def step_agent(page: Page) -> None:
    page.goto(BASE + "/agents")
    page.wait_for_load_state("networkidle")
    shot(page, "15-agents-empty")
    page.get_by_role("button", name="New agent").first.click()
    d = dialog(page)
    d.wait_for()
    d.get_by_label("Name").fill("HR Assistant")
    d.get_by_label("Description").fill("Answers employee questions about leave, remote work and expenses.")
    shot(page, "16-agent-create")
    d.get_by_role("button", name="Create").click()
    page.wait_for_url("**/agents/*", timeout=20000)
    page.wait_for_load_state("networkidle")
    shot(page, "17-agent-setup")
    page.get_by_label("Instructions").fill(
        "You are the HR assistant for our company. Answer briefly and only from the HR policies. "
        "If the answer is not in the policies, say you do not know and suggest contacting HR."
    )
    try:
        page.get_by_label("Welcome message").fill("Hi! Ask me anything about leave, remote work or expenses.")
    except Exception:
        traceback.print_exc()
    page.get_by_text("HR Policies", exact=True).first.click()
    page.wait_for_timeout(600)
    shot(page, "18-agent-setup-filled")
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_timeout(1500)
    print("agent url", page.url)
    (HERE / "agent_url.txt").write_text(page.url.split("?")[0])


def step_agentfix(page: Page) -> None:
    page.goto(agent_url() + "?tab=setup")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(800)
    ta = page.get_by_label("Instructions")
    ta.press("End")
    ta.type(" ")
    page.evaluate("window.scrollTo(0,0)")
    page.wait_for_timeout(500)
    shot(page, "18-agent-setup-filled")
    page.get_by_role("button", name="Discard").click()


def agent_url() -> str:
    return (HERE / "agent_url.txt").read_text().strip()


def step_playground(page: Page) -> None:
    page.goto(agent_url() + "?tab=playground")
    page.wait_for_load_state("networkidle")
    shot(page, "19-playground-empty")
    box = page.get_by_placeholder("Message HR Assistant…")
    box.fill("How many annual leave days do I get, and can I work remotely?")
    box.press("Enter")
    page.wait_for_timeout(2500)
    shot(page, "20-playground-thinking")
    page.get_by_role("button", name="Send").wait_for(timeout=300000)
    page.wait_for_timeout(1500)
    shot(page, "21-playground-answer")
    page.get_by_role("button", name="Sources").first.click()
    page.wait_for_timeout(500)
    page.locator("button[aria-pressed]").first.click()
    shot(page, "22-playground-sources")


def step_api(page: Page) -> None:
    page.goto(agent_url() + "?tab=api")
    page.wait_for_load_state("networkidle")
    shot(page, "23-api-tab")
    page.get_by_role("button", name="Create key").first.click()
    d = dialog(page)
    d.wait_for()
    d.get_by_label("Key name").fill("HR portal")
    shot(page, "24-api-key-create")
    d.get_by_role("button", name="Create").click()
    page.get_by_text("Your new API key").wait_for()
    key = page.evaluate(
        "(() => { const t=[...document.querySelectorAll('[role=dialog] *')].map(e=>e.childElementCount===0?e.textContent:'').find(s=>/^wb-[A-Za-z0-9_-]{20,}$/.test((s||'').trim())); return (t||'').trim() })()"
    )
    if not key:
        key = page.evaluate(
            "(() => { const i=[...document.querySelectorAll('[role=dialog] input')].map(e=>e.value).find(v=>/^wb-/.test(v)); return i||'' })()"
        )
    (HERE / "key.txt").write_text(key)
    print("key captured:", bool(key))
    page.add_style_tag(
        content="[role=dialog] code, [role=dialog] input[readonly], [role=dialog] .font-mono { filter: blur(5px); }"
    )
    shot(page, "25-api-key-created")
    page.get_by_role("button", name="I have copied it").click()
    page.wait_for_timeout(600)
    shot(page, "26-api-tab-keys", full=True)


def call_api() -> None:
    key = (HERE / "key.txt").read_text().strip()
    agent_id = agent_url().rsplit("/", 1)[-1]
    body = {
        "model": agent_id,
        "messages": [{"role": "user", "content": "What is the monthly taxi limit?"}],
    }
    req = urllib.request.Request(
        BASE + "/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=300) as r:
        out = json.loads(r.read())
    (HERE / "api_completion.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print("api ok:", out["choices"][0]["message"]["content"][:200])


def step_after_api(page: Page) -> None:
    page.goto(agent_url() + "?tab=playground")
    page.wait_for_load_state("networkidle")
    shot(page, "27-playground-history")
    page.goto(BASE + "/agents")
    page.wait_for_load_state("networkidle")
    shot(page, "28-agents-list")
    page.goto(BASE + "/")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(800)
    shot(page, "29-overview")


def step_settings(page: Page) -> None:
    page.goto(BASE + "/settings")
    page.wait_for_load_state("networkidle")
    shot(page, "30-settings")
    page.get_by_role("button", name="Add user").first.click()
    d = dialog(page)
    d.wait_for()
    d.get_by_label("Full name").fill("Karim Hassan")
    d.get_by_label("Email").fill("karim@company.local")
    alphabet = string.ascii_letters + string.digits
    d.get_by_label("Password").first.fill("".join(secrets.choice(alphabet) for _ in range(14)) + "!4")
    try:
        d.get_by_label("Role").select_option("editor")
    except Exception:
        try:
            d.get_by_text("Editor", exact=True).first.click()
        except Exception:
            traceback.print_exc()
    shot(page, "31-add-user")
    d.get_by_role("button", name="Add user").last.click()
    page.wait_for_timeout(1500)
    page.get_by_role("heading", name="Users").first.scroll_into_view_if_needed()
    page.wait_for_timeout(500)
    shot(page, "32-users")


def step_audit(page: Page) -> None:
    page.goto(BASE + "/audit")
    page.wait_for_load_state("networkidle")
    shot(page, "33-audit")


def step_palette(page: Page) -> None:
    page.goto(BASE + "/")
    page.wait_for_load_state("networkidle")
    page.keyboard.press("Control+k")
    page.wait_for_timeout(600)
    page.keyboard.type("hr")
    shot(page, "34-palette")
    page.keyboard.press("Escape")


def step_arabic(page: Page) -> None:
    prefs(page, "ar", "dark")
    page.goto(BASE + "/")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(800)
    shot(page, "35-ar-dark-overview")
    page.goto(agent_url() + "?tab=playground")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(800)
    shot(page, "36-ar-dark-agent")
    prefs(page, "en", "light")


def step_logout(page: Page) -> None:
    page.goto(BASE + "/")
    page.wait_for_load_state("networkidle")
    import re
    page.get_by_role("button", name=re.compile(NAME)).filter(visible=True).last.click()
    page.wait_for_timeout(400)
    shot(page, "37-user-menu")
    page.get_by_text("Sign out").filter(visible=True).first.click()
    page.wait_for_url("**/login**", timeout=15000)
    page.wait_for_load_state("networkidle")
    shot(page, "38-login")


STEPS = [
    ("setup", step_setup),
    ("models", step_models),
    ("knowledge", step_knowledge),
    ("retrieval", step_retrieval),
    ("agent", step_agent),
    ("agentfix", step_agentfix),
    ("playground", step_playground),
    ("api", step_api),
    ("callapi", None),
    ("after", step_after_api),
    ("settings", step_settings),
    ("audit", step_audit),
    ("palette", step_palette),
    ("arabic", step_arabic),
    ("logout", step_logout),
]


def main() -> None:
    arg = sys.argv[1] if len(sys.argv) > 1 else "all"
    only = None
    start = 0
    if arg.startswith("from:"):
        start = [n for n, _ in STEPS].index(arg[5:])
    elif arg != "all":
        only = set(arg.split(","))
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5, locale="en-US")
        page = ctx.new_page()
        logged_in = False
        for i, (name, fn) in enumerate(STEPS):
            if i < start or (only and name not in only):
                continue
            if name != "setup" and not logged_in and fn is not None:
                login(page)
                logged_in = True
            if name == "setup":
                logged_in = True
            print("==", name, flush=True)
            try:
                call_api() if fn is None else fn(page)
            except Exception:
                traceback.print_exc()
                shot(page, f"zz-error-{name}")
                if only is None:
                    raise
        browser.close()


if __name__ == "__main__":
    os.chdir(HERE)
    main()
