# دليل التشغيل — Workbook AI Orchestrator

الدليل ده بيشرح إزاي تشغّل المشروع من الصفر على **Windows + WSL (Ubuntu)** أو على **Linux**،
وإزاي تحدّثه وتحل المشاكل الشائعة. لو مستعجل، الـ [README](../README.md) فيه التشغيل السريع.

---

## 1. المتطلبات

| الحاجة | الحد الأدنى |
|---|---|
| Docker | Docker Desktop (ويندوز/ماك) أو Docker Engine (لينكس) — مع Compose v2 (`docker compose version`) |
| Git | أي إصدار حديث |
| الرامات | 4 جيجا فاضيين على الأقل لو هتشغّل الموديلات المحلية (8 أفضل) |
| المساحة | ~6 جيجا (الصور + الموديلات + الداتابيز) |

---

## 2. تجهيز Windows + WSL (مرة واحدة بس)

1. **ثبّت WSL و Ubuntu** — افتح PowerShell كـ Administrator:
   ```powershell
   wsl --install -d Ubuntu
   ```
   اعمل restart، وافتح Ubuntu واعمل يوزر وباسورد.

2. **ثبّت Docker Desktop** من الموقع الرسمي، وبعد التسطيب:
   - *Settings → General* → علّم على **Use the WSL 2 based engine**.
   - *Settings → Resources → WSL integration* → فعّل **Ubuntu**.
   - اضغط **Apply & restart**.

3. **اتأكد من Ubuntu** إن Docker شغال:
   ```bash
   docker version
   docker compose version
   ```

4. **إعداد Git جوه Ubuntu** (مرة واحدة):
   ```bash
   sudo apt update && sudo apt install -y git openssl
   git config --global user.name  "اسمك"
   git config --global user.email "your-email@example.com"
   git config --global core.autocrlf input
   ```

> **مهم:** اعمل clone للمشروع جوه الـ home بتاع لينكس (`~/projects/...`)، **مش** تحت `/mnt/c/...`.
> الملفات على `/mnt/c` أبطأ بكتير مع Docker، وممكن تبوّظ نهايات السطور في السكربتات.

### تسجيل الدخول على GitHub من WSL

GitHub مش بيقبل الباسورد العادي في `git push`. أسهل طريقة هي **GitHub CLI**:

```bash
sudo apt install -y gh
gh auth login          # اختار GitHub.com → HTTPS → Login with a web browser
gh auth setup-git
```

(أو استخدم SSH key: `ssh-keygen -t ed25519` وضيف `~/.ssh/id_ed25519.pub` في GitHub → Settings → SSH keys.)

---

## 3. أول تشغيل

```bash
mkdir -p ~/projects && cd ~/projects
git clone https://github.com/ahmadashrafgalal/Workbook-AI-Orchestrator-.git
cd Workbook-AI-Orchestrator-

./scripts/setup.sh --start
```

اللي بيحصل:

1. السكربت بيعمل ملف `.env` من `.env.example` ويحط فيه أسرار عشوائية جديدة
   (`SECRET_KEY`, `ENCRYPTION_KEY`, `POSTGRES_PASSWORD`, `REDIS_PASSWORD`). لو `.env` موجود مش بيلمسه.
2. بيتأكد إن Docker شغال.
3. بيعمل `docker compose up -d --build` — أول مرة بتاخد كام دقيقة عشان بيبني الصور.

افتح **<http://localhost:8080>** من المتصفح في ويندوز عادي، واعمل **حساب الأدمن** (الشاشة دي بتظهر مرة واحدة).

### الموديلات المحلية

أول تشغيل بينزّل موديلين في الخلفية (~1.5 جيجا):
`qwen2.5:1.5b` للشات و `qwen3-embedding:0.6b` للبحث في المستندات. تابع التنزيل:

```bash
docker compose logs -f ollama-init
```

عايز تغيّرهم؟ عدّل `LOCAL_CHAT_MODEL` و `LOCAL_EMBEDDING_MODEL` في `.env` **قبل** أول تشغيل.
وتقدر تنزّل أي موديل تاني بعدين من صفحة **Models → Download model**.

### من غير موديلات محلية (Cloud فقط)

```bash
./scripts/setup.sh --cloud --start
```

وبعدها من **Models** ضيف مزوّد OpenAI أو Gemini أو أي سيرفر متوافق مع OpenAI.

---

## 4. التأكد إن كل حاجة شغالة

```bash
docker compose ps
```

المفروض تلاقي `db`, `redis`, `api`, `worker`, `web` (و `ollama`) حالتهم `running` / `healthy`،
و `migrate` و `ollama-init` حالتهم `exited (0)` — ده طبيعي، دول بيشتغلوا مرة ويقفلوا.

```bash
# الـ API والداتابيز والـ Redis — لازم يرجع "status": "ok"
docker compose exec api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/ready').read().decode())"

# الواجهة — لازم يرجع HTTP/1.1 200 OK
curl -sI http://localhost:8080 | head -1
```

---

## 5. الشغل اليومي

| عايز | الأمر |
|---|---|
| تجيب آخر تعديلات وتشغّلها | `git pull && docker compose up -d --build` |
| تشوف اللوجز | `docker compose logs -f api worker` |
| توقف المشروع (الداتا محفوظة) | `docker compose down` |
| تمسح **كل حاجة** (داتابيز + ملفات مرفوعة + موديلات) | `docker compose down -v` ⚠️ |
| تفتح الداتابيز | `docker compose exec db psql -U workbook workbook` |
| باك أب للداتابيز | `docker compose exec db pg_dump -U workbook workbook > backup.sql` |

### وضع التطوير (hot reload للواجهة)

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
cd web && npm install && WORKBOOK_BACKEND_URL=http://localhost:8000 npm run dev
```

الواجهة على <http://localhost:5173>، والـ API docs على <http://localhost:8000/api/docs>.
(محتاج Node.js 22: `curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - && sudo apt install -y nodejs`.)

### التستات

```bash
docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm api-test
cd web && npm run typecheck
```

---

## 6. حل المشاكل

| المشكلة | الحل |
|---|---|
| `Set SECRET_KEY in .env` أو متغير تاني | مفيش `.env` أو فيه سر فاضي — شغّل `./scripts/setup.sh`. |
| `permission denied: ./scripts/setup.sh` | `chmod +x scripts/setup.sh` أو `bash scripts/setup.sh`. |
| `$'\r': command not found` | الملفات اتعملها checkout بنهايات سطور ويندوز. اعمل clone جوه WSL (مش `/mnt/c`) بعد `git config --global core.autocrlf input`. |
| `Cannot connect to the Docker daemon` | شغّل Docker Desktop، وفعّل *Settings → Resources → WSL integration* لـ Ubuntu. |
| البورت 8080 مستخدم | حط `WEB_PORT=8090` في `.env` وبعدين `docker compose up -d`. |
| الشات بيقول مفيش موديل جاهز | الموديلات لسه بتتنزل: `docker compose logs -f ollama-init`. |
| المستندات واقفة على *Processing* | `docker compose logs -f worker` — غالبًا موديل الـ embedding لسه مش جاهز. |
| `pull access denied` أو بطء في التنزيل | مشكلة نت/Docker Hub — جرّب تاني، أو `docker compose pull` لوحده الأول. |
| عايز تبدأ من الأول خالص | `docker compose down -v && rm .env && ./scripts/setup.sh --start` ⚠️ بيمسح كل الداتا. |

> **متغيّرش `ENCRYPTION_KEY`** بعد ما تضيف مزوّدين سحابيين — مفاتيح الـ API المتخزنة هتبقى مش مقروءة.
> **ومترفعش `.env` على GitHub أبدًا** — هو أصلًا في `.gitignore`.
