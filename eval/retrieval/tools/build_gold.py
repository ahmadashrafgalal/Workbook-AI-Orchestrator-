"""Write eval/retrieval/gold.jsonl from the question list below.

Keeping the gold set in Python (rather than hand-editing JSONL) avoids quoting mistakes
in Arabic text. Run tools/verify_gold.py afterwards.

Usage:
    python tools/build_gold.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "gold.jsonl"

HR = "hr-policy-ar.md"
CTR = "contractor-policy-ar.md"
SEC = "it-security-policy-en.docx"
MAN = "product-manual-en.pdf"
CSV = "expense-limits.csv"
FAQ = "faq.html"
REG = "work-regulations.json"


def q(category, lang, question, expected_answer, answer_keywords, evidence_any, source,
      *, evidence_all=None, history=None, answerable=True):
    item = {
        "category": category,
        "lang": lang,
        "question": question,
    }
    if history:
        item["history"] = [{"role": r, "content": c} for r, c in history]
    item.update({
        "answerable": answerable,
        "expected_answer": expected_answer,
        "answer_keywords": answer_keywords,
        "evidence_any": evidence_any,
    })
    if evidence_all:
        item["evidence_all"] = evidence_all
    item["source"] = source
    return item


QUESTIONS = [
    # ------------------------------------------------------------------ fact_ar
    q("fact_ar", "ar", "كم مرة يحق للعاملة الحصول على إجازة الوضع طوال مدة خدمتها بالشركة؟",
      "ثلاث مرات طوال مدة الخدمة، ومدة كل إجازة وضع أربعة أشهر (120 يومًا) بأجر كامل.",
      ["ثلاث مرات"], ["يحق للعاملة الحصول على إجازة الوضع"], HR),
    q("fact_ar", "ar", "ما نسبة علاوة الترقية التي تُصرف للعامل عند ترقيته؟",
      "علاوة ترقية بنسبة 10% من الأجر الأساسي اعتبارًا من الشهر التالي لقرار الترقية.",
      ["10%"], ["تُصرف علاوة ترقية بنسبة"], HR),
    q("fact_ar", "ar", "ما الحد الأقصى للسلفة الشخصية التي يجوز للعامل الحصول عليها؟",
      "سلفة بدون فوائد لا تتجاوز ثلاثة أضعاف الأجر الأساسي، تُسدد خلال 12 شهرًا كحد أقصى.",
      ["ثلاثة أضعاف"], ["سلفة شخصية بدون فوائد لا تتجاوز"], HR),
    q("fact_ar", "ar", "في أي شهور يُجرى تقييم الأداء السنوي للعاملين؟",
      "يُجرى خلال شهري مايو ويونيو من كل عام على النموذج HR-PA-05.",
      ["مايو", "يونيو"], ["يُجرى تقييم الأداء السنوي لجميع العاملين خلال"], HR),
    q("fact_ar", "ar", "ما قيمة بدل الاتصالات الشهري الذي يُصرف للعامل الذي يعمل عن بُعد بانتظام؟",
      "350 جنيهًا مصريًا شهريًا تُضاف إلى الراتب.",
      ["350"], ["يُصرف للعامل الذي يعمل عن بُعد بانتظام", "Remote work connectivity allowance"], [HR, CSV]),

    # ------------------------------------------------------------------ fact_en
    q("fact_en", "en", "What is the minimum password length for regular user accounts at Orbitra?",
      "Regular user passwords must be at least 14 characters long (privileged accounts need 20).",
      ["14"], ["All user passwords must be at least 14 characters long"], SEC),
    q("fact_en", "en", "How many failed login attempts lock an account, and for how long?",
      "5 consecutive failed attempts lock the account for 30 minutes, after which it unlocks automatically.",
      ["5", "30 minutes"], ["locked automatically after 5 consecutive failed login", "The lockout lasts 30 minutes"], SEC),
    q("fact_en", "en", "What are the minimum and recommended RAM requirements for Orbitra Route Planner 3.2?",
      "Minimum 8 GB of RAM; 16 GB is recommended.",
      ["8 GB", "16 GB"], ["Memory (RAM) 8 GB 16 GB"], MAN),
    q("fact_en", "en", "Which network port must be open for Route Planner to reach the license server?",
      "TCP port 27015 to the floating license server.",
      ["27015"], ["TCP 27015 to the floating license server", "Check that TCP port 27015 is open"], MAN),
    q("fact_en", "en", "What are the IT helpdesk working hours?",
      "Sunday to Thursday 8:00 AM to 8:00 PM Cairo time, and Saturday 10:00 AM to 4:00 PM.",
      ["8:00 AM", "8:00 PM"], ["Sunday to Thursday from 8:00 AM to 8:00 PM"], FAQ),

    # ------------------------------------------------------------------ dialect_eg
    q("dialect_eg", "ar", "عايز أعرف ليا كام يوم أجازة في السنة؟",
      "21 يوم عمل إجازة اعتيادية في السنة، وتزيد إلى 30 يومًا بعد عشر سنوات خدمة أو بعد سن الخمسين.",
      ["21", "30"], ["يستحق العامل إجازة اعتيادية سنوية مدفوعة الأجر", "يستحق العامل إجازة اعتيادية سنوية مدتها 21 يوم عمل"], [HR, REG]),
    q("dialect_eg", "ar", "لو تعبت وقعدت في البيت من غير تقرير طبي، أقدر آخد كام يوم؟",
      "3 أيام في السنة بدون تقرير طبي، بحد أقصى يوم واحد في كل مرة.",
      ["3 أيام", "يوم واحد"], ["يجوز للعامل الحصول على إجازة مرضية لمدة"], HR),
    q("dialect_eg", "ar", "هو أنا ينفع أشتغل من البيت وأنا لسه في فترة الاختبار؟",
      "لا، العمل عن بُعد غير مسموح خلال فترة الاختبار.",
      ["لا"], ["لا يجوز العمل عن بُعد خلال فترة الاختبار", "العمل عن بُعد غير متاح خلال فترة الاختبار"], [HR, FAQ]),
    q("dialect_eg", "ar", "المرتب بينزل يوم كام في الشهر؟",
      "يوم 25 من كل شهر، ولو وافق عطلة يُصرف في آخر يوم عمل قبله.",
      ["25"], ["يُصرف المرتب في اليوم 25 من كل شهر"], FAQ),
    q("dialect_eg", "ar", "مراتي لسه والدة، ليا أجازة أبوة كام يوم؟",
      "إجازة أبوة مدفوعة الأجر مدتها 5 أيام عمل تُستخدم خلال 30 يومًا من الولادة.",
      ["5 أيام"], ["عند ولادة طفل له إجازة أبوة مدفوعة الأجر"], HR),

    # ------------------------------------------------------------------ cross_lingual
    q("cross_lingual", "en", "How long is paid maternity leave for a female employee?",
      "Four months (120 days) at full pay, up to three times during her service.",
      ["120"], ["تستحق العاملة إجازة وضع مدفوعة الأجر بالكامل مدتها"], HR),
    q("cross_lingual", "en", "Is there a grace period for arriving late, and how often can it be used?",
      "Yes, a 10-minute grace period after the official start time, usable at most 4 times per month.",
      ["10", "4 times"], ["يُمنح العامل فترة سماح مدتها عشر دقائق"], REG),
    q("cross_lingual", "ar", "خلال كم ساعة يجب الإبلاغ عن حادثة أمن معلومات، وإلى أي جهة؟",
      "خلال 4 ساعات من اكتشافها إلى مركز العمليات الأمنية (SOC) على soc@orbitra.example أو التحويلة 7777.",
      ["4 ساعات", "soc@orbitra.example"], ["reported within 4 hours of discovery"], SEC),
    q("cross_lingual", "ar", "ما الحد الأدنى لمساحة القرص المطلوبة لتثبيت برنامج Orbitra Route Planner 3.2؟",
      "الحد الأدنى 4 GB من المساحة الحرة، والموصى به 20 GB على قرص SSD.",
      ["4 GB"], ["Free disk space 4 GB 20 GB SSD"], MAN),
    q("cross_lingual", "ar", "كل كم يومًا يجب تغيير كلمة المرور لحسابات المستخدمين العادية؟",
      "كل 180 يومًا، ولا يجوز إعادة استخدام آخر 12 كلمة مرور.",
      ["180"], ["Passwords must be changed every 180 days"], SEC),

    # ------------------------------------------------------------------ code_lookup
    q("code_lookup", "en", "What does error E-1042 mean in Route Planner?",
      "E-1042 means the map tile cache is corrupted; purge it via Tools > Options > Map Cache > Purge Cache and restart.",
      ["E-1042", "cache"], ["E-1042: Map tile cache corrupted"], MAN),
    q("code_lookup", "en", "What is warning W-0301?",
      "W-0301 is a time window conflict: a stop cannot be reached within its delivery time window; the plan can still be saved.",
      ["W-0301", "time window"], ["W-0301: Time window conflict"], MAN),
    q("code_lookup", "ar", "ما هو حد المصروف الخاص بالكود EXP-07 ومن يعتمده؟",
      "EXP-07 للهاتف المحمول والإنترنت: 450 جنيهًا شهريًا، ويعتمده مدير الإدارة.",
      ["450", "EXP-07"], ["الهاتف المحمول والإنترنت", "Mobile phone and internet"], CSV),
    q("code_lookup", "en", "What is ORB-REG-2024?",
      "ORB-REG-2024 is Orbitra's Work Regulations and Penalties (لائحة تنظيم العمل والجزاءات), issued on 2024-01-01.",
      ["ORB-REG-2024", "2024-01-01"], ["لائحة تنظيم العمل والجزاءات لشركة أوربيترا للأنظمة", "لائحة تنظيم العمل والجزاءات رقم ORB-REG-2024"], [REG, HR]),
    q("code_lookup", "en", "How do I resolve error E-2210?",
      "E-2210 (vehicle capacity exceeded): check capacity in the Vehicle panel, split the route with Ctrl+Shift+S or use a larger vehicle class, then re-run optimization with Ctrl+Shift+R.",
      ["Ctrl+Shift+S", "E-2210"], ["E-2210: Vehicle capacity exceeded", "Split the route with Ctrl+Shift+S"], MAN),

    # ------------------------------------------------------------------ article_lookup
    q("article_lookup", "ar", "المادة 12 بتقول ايه؟",
      "المادة 12 (إجازة الحج): من أمضى خمس سنوات متصلة يستحق 30 يومًا بأجر كامل لأداء الحج مرة واحدة طوال الخدمة.",
      ["30", "الحج"], ["لأداء فريضة الحج أو زيارة بيت المقدس"], REG),
    q("article_lookup", "en", "What does article 17 say about gifts from suppliers?",
      "Employees may not accept gifts from clients or suppliers worth more than EGP 500; any such gift must be disclosed and handed to Compliance.",
      ["500"], ["لا يجوز للعامل قبول هدايا من العملاء أو الموردين"], REG),
    q("article_lookup", "ar", "ما نص المادة 24 من لائحة تنظيم العمل؟",
      "لا يزيد مجموع الخصم التأديبي على أجر أربعة أيام في الشهر، ولا يزيد الخصم عن المخالفة الواحدة على أجر خمسة أيام.",
      ["أربعة أيام", "خمسة أيام"], ["على أجر أربعة أيام في الشهر الواحد"], REG),
    q("article_lookup", "en", "What does article 30 of the work regulations specify?",
      "Article 30 sets the grievance committee: 3 members (HR Manager as chair, a Legal representative, and an elected employee representative for 2 years).",
      ["3 members"], ["تُشكل لجنة التظلمات من ثلاثة أعضاء"], REG),
    q("article_lookup", "ar", "المادة 7 بتتكلم عن إيه؟",
      "أذونات الخروج: إذنان في الشهر بحد أقصى ساعتين للإذن، وما زاد يُخصم نصف يوم من رصيد الإجازة الاعتيادية.",
      ["إذنان", "ساعتين"], ["إذنين للخروج المبكر أو التأخير في الحضور"], REG),

    # ------------------------------------------------------------------ json_rule_semantic
    q("json_rule_semantic", "ar", "هل يجوز التدخين داخل المستودعات؟ وما عقوبته في أول مرة؟",
      "لا، يُعد مخالفة جسيمة، وعقوبته أول مرة خصم ثلاثة أيام من الأجر.",
      ["ثلاثة أيام"], ["ويُعد التدخين داخل المستودعات مخالفة جسيمة"], REG),
    q("json_rule_semantic", "en", "What happens if an employee clocks in on behalf of a colleague?",
      "It is a serious violation and both are penalised: 2 days' deduction the first time, 5 days the second, then referral for dismissal.",
      ["2 days", "both"], ["ويُعد إثبات الحضور نيابة عن عامل آخر مخالفة جسيمة"], REG),
    q("json_rule_semantic", "ar", "متى تُمحى الجزاءات التأديبية من ملف العامل؟",
      "الإنذار بعد ستة أشهر، والخصم أو تأجيل العلاوة بعد سنة، والحرمان من العلاوة أو خفض الأجر بعد سنتين.",
      ["ستة أشهر", "سنة"], ["تُمحى الجزاءات التأديبية الموقعة على العامل"], REG),
    q("json_rule_semantic", "en", "Can a disciplinary penalty be imposed on me without an investigation?",
      "No, except a written warning. You must be notified in writing at least 3 working days before the investigation, and the penalty cannot be imposed more than 30 days after it ends.",
      ["written warning", "3 working days"], ["لا يجوز توقيع جزاء على العامل إلا بعد إبلاغه كتابة"], REG),
    q("json_rule_semantic", "ar", "كيف أبلغ عن مخالفة مالية دون الكشف عن هويتي؟",
      "عبر الخط الساخن للأخلاقيات على التحويلة 7070 أو البريد ethics@orbitra.example، مع حماية المبلغ حسن النية.",
      ["7070", "ethics@orbitra.example"], ["عبر الخط الساخن للأخلاقيات على الرقم الداخلي 7070"], REG),

    # ------------------------------------------------------------------ penalty_ladder
    q("penalty_ladder", "ar", "لو اتأخرت ربع ساعة للمرة التانية ايه الجزاء؟",
      "التأخير حتى 15 دقيقة بعد فترة السماح للمرة الثانية: خصم ربع يوم من الأجر.",
      ["ربع يوم"], ["التأخير حتى 15 دقيقة بعد فترة السماح"], REG),
    q("penalty_ladder", "en", "What is the penalty for arriving more than an hour late without permission for the third time?",
      "Deduction of three days' pay (خصم ثلاثة أيام من الأجر).",
      ["three days"], ["التأخير أكثر من 60 دقيقة دون إذن"], REG),
    q("penalty_ladder", "ar", "اتأخرت 20 دقيقة أول مرة، هيتعمل لي إيه؟",
      "التأخير أكثر من 15 وحتى 30 دقيقة لأول مرة: خصم ربع يوم من الأجر.",
      ["ربع يوم"], ["التأخير أكثر من 15 دقيقة وحتى 30 دقيقة"], REG),
    q("penalty_ladder", "ar", "ما جزاء الانصراف قبل الموعد الرسمي دون إذن للمرة الثانية؟",
      "خصم نصف يوم من الأجر (الأولى إنذار كتابي، والثالثة خصم يوم).",
      ["نصف يوم"], ["الانصراف قبل الموعد الرسمي دون إذن"], REG),
    q("penalty_ladder", "en", "What is the penalty for using a company fleet vehicle for personal purposes a second time?",
      "A deduction of five days' pay; a third time leads to referral for investigation ahead of dismissal.",
      ["five days"], ["استخدام سيارة الأسطول لأغراض شخصية"], REG),

    # ------------------------------------------------------------------ distractor (employee vs contractor)
    q("distractor", "ar", "أنا موظف معيّن بعقد عمل في أوربيترا ومش متعاقد مستقل، كام يوم إجازة سنوية بستحق؟",
      "21 يوم عمل في السنة للعامل المعين، تزيد إلى 30 يومًا بعد عشر سنوات خدمة (وليس 10 أيام الخاصة بالمتعاقدين).",
      ["21"], ["يستحق العامل إجازة اعتيادية سنوية مدفوعة الأجر", "يستحق العامل إجازة اعتيادية سنوية مدتها 21 يوم عمل"], [HR, REG]),
    q("distractor", "en", "As a full-time Orbitra employee (not a contractor), how many days per week can I work remotely, and who must approve it?",
      "Employees may work remotely up to 2 days per week with the direct manager's approval (the no-limit rule applies only to contractors).",
      ["2 days", "direct manager"], ["يحق للعامل العمل عن بُعد بحد أقصى"], HR),
    q("distractor", "ar", "بالنسبة للعاملين المعينين وليس المتعاقدين، ما نسبة أجر ساعات العمل الإضافي الليلية؟",
      "170% من أجر الساعة للساعات الإضافية الليلية بعد الساعة 9 مساءً (المتعاقد يُحاسب بنسبة 100% فقط).",
      ["170%"], ["ساعات إضافية ليلية (بعد الساعة 9 مساءً)"], HR),
    q("distractor", "ar", "موظف معيّن (مش متعاقد) عنده 6 سنين خدمة وعايز يستقيل، فترة الإخطار قد إيه؟",
      "شهران (60 يومًا) لأن مدة خدمته لا تتجاوز عشر سنوات، وليس 14 يومًا الخاصة بالمتعاقدين.",
      ["60"], ["إذا كانت مدة خدمة العامل لا تتجاوز عشر سنوات"], HR),
    q("distractor", "en", "For a permanent employee below manager grade (not a contractor), what is the domestic overnight travel allowance?",
      "EGP 1,200 per night for employees (EGP 1,800 for manager grade and above); the EGP 900 rate applies only to contractors.",
      ["1,200"], ["بدل سفر يومي (بدل مبيت) قدره"], HR),

    # ------------------------------------------------------------------ multi_hop
    q("multi_hop", "ar", "اتأخرت ربع ساعة من شهرين وخدت إنذار، لو اتأخرت ربع ساعة تاني النهارده هل تتحسب مرة تانية؟ وإيه الجزاء؟",
      "نعم، لأن المخالفة تكررت خلال 180 يومًا من الجزاء السابق فتُعد مرة ثانية، والجزاء خصم ربع يوم من الأجر.",
      ["180", "ربع يوم"], ["التأخير حتى 15 دقيقة بعد فترة السماح"], REG,
      evidence_all=["التأخير حتى 15 دقيقة بعد فترة السماح", "خلال 180 يومًا من تاريخ توقيع الجزاء السابق"]),
    q("multi_hop", "en", "If I use my personal car for a 120 km business trip, how much will I be reimbursed, and who approves the claim?",
      "4.5 EGP per km x 120 km = 540 EGP, approved by the Direct Manager (policy EXP-06).",
      ["540", "Direct Manager"], ["Personal car mileage", "يُصرف للعامل الذي يستخدم سيارته الخاصة"], [HR, CSV],
      evidence_all=["يُصرف للعامل الذي يستخدم سيارته الخاصة", "Personal car mileage"]),
    q("multi_hop", "ar", "موظف عنده 12 سنة خدمة: كم يوم إجازة اعتيادية يستحق، وما مدة الإخطار إذا أراد الاستقالة؟",
      "يستحق 30 يوم عمل إجازة سنوية، ومدة الإخطار ثلاثة أشهر (90 يومًا) لأن خدمته تزيد على عشر سنوات.",
      ["30", "90"], ["سنويًا للعامل الذي أمضى عشر سنوات متصلة"], HR,
      evidence_all=["سنويًا للعامل الذي أمضى عشر سنوات متصلة", "إذا زادت مدة الخدمة على عشر سنوات"]),
    q("multi_hop", "en", "I lost my work laptop. Within how long must I report it to the SOC, and by when must I file the official police report?",
      "Report to the SOC (soc@orbitra.example / ext. 7777) within 4 hours of discovery, then file the official report within 48 hours and attach it to the ticket.",
      ["4 hours", "48 hours"], ["reported within 4 hours of discovery"], [SEC, FAQ],
      evidence_all=["reported within 4 hours of discovery", "ثم قدم محضرًا رسميًا خلال 48 ساعة"]),
    q("multi_hop", "ar", "لو غبت يوم من غير إذن للمرة التالتة، هيتخصم مني كام؟ وهل في حد أقصى للخصم في الشهر؟",
      "خصم ثلاثة أيام بالإضافة إلى أجر يوم الغياب، مع مراعاة ألا يزيد الخصم التأديبي على أجر أربعة أيام في الشهر.",
      ["ثلاثة أيام", "أربعة أيام"], ["الغياب يومًا واحدًا بدون إذن"], REG,
      evidence_all=["الغياب يومًا واحدًا بدون إذن", "على أجر أربعة أيام في الشهر الواحد"]),

    # ------------------------------------------------------------------ table_csv
    q("table_csv", "en", "What is the expense limit for business meals with clients, and who approves it?",
      "EGP 2500 per event, approved by the Department Director (EXP-03).",
      ["2500", "Department Director"], ["Business meals with clients"], CSV),
    q("table_csv", "ar", "ما حد مصروفات وقود سيارات التوزيع ومن يعتمده؟",
      "9000 جنيه لكل مركبة شهريًا (EXP-14)، ويعتمده Fleet Operations Manager.",
      ["9000"], ["وقود سيارات التوزيع"], CSV),
    q("table_csv", "en", "Which policy code covers international conference registration, and what is its limit?",
      "EXP-10: EGP 40000 per event, approved by the Chief Executive Officer.",
      ["EXP-10", "40000"], ["Conference registration (international)"], CSV),
    q("table_csv", "en", "Who approves individual software subscriptions and what is the yearly cap?",
      "The IT Director approves; the cap is EGP 3000 per year (EXP-12).",
      ["IT Director", "3000"], ["Software subscriptions (individual)"], CSV),
    q("table_csv", "ar", "كام حد الإقامة الفندقية الداخلية للي درجته مدير أو أعلى؟",
      "1800 جنيه في الليلة (EXP-02)، ويعتمده Department Director.",
      ["1800"], ["إقامة فندقية داخلية لدرجة مدير فأعلى"], CSV),

    # ------------------------------------------------------------------ follow_up
    q("follow_up", "ar", "وده محتاج موافقة مين؟",
      "موافقة المدير المباشر، ويُقدم الطلب على النموذج HR-RW-01 قبلها بـ 48 ساعة.",
      ["المدير المباشر"], ["يحق للعامل العمل عن بُعد بحد أقصى"], HR,
      history=[("user", "كام يوم أقدر أشتغل من البيت في الأسبوع؟"),
               ("assistant", "يحق للعامل العمل عن بُعد بحد أقصى يومين في الأسبوع.")]),
    q("follow_up", "en", "How do I fix it?",
      "Close all open plans, open Tools > Options > Map Cache and click Purge Cache, then restart Route Planner.",
      ["Purge Cache"], ["Open Tools > Options > Map Cache and click Purge Cache"], MAN,
      history=[("user", "What does error E-1042 mean?"),
               ("assistant", "E-1042 means the local map tile cache is corrupted.")]),
    q("follow_up", "ar", "وينفع تتمد؟",
      "لا، لا يجوز مد فترة الاختبار ولا التعيين تحت الاختبار أكثر من مرة.",
      ["لا يجوز"], ["ولا يجوز مد فترة الاختبار"], HR,
      history=[("user", "ما هي فترة الاختبار للموظف الجديد؟"),
               ("assistant", "ثلاثة أشهر تبدأ من تاريخ استلام العمل.")]),
    q("follow_up", "en", "And how early do I have to request the advance for it?",
      "At least 5 working days before travel, through the Orbitra Portal; it must be settled within 10 working days of return.",
      ["5 working days"], ["يجوز للعامل طلب سلفة مستديمة للسفر"], HR,
      history=[("user", "How much is the domestic travel allowance for employees?"),
               ("assistant", "EGP 1,200 per night, or EGP 1,800 for manager grade and above.")]),
    q("follow_up", "ar", "واللجنة بتاخد قد إيه عشان ترد؟",
      "تبت لجنة التظلمات خلال عشرة أيام عمل من تقديم التظلم، وقرارها نهائي داخل الشركة.",
      ["عشرة أيام"], ["تبت لجنة التظلمات في التظلم خلال عشرة أيام عمل"], REG,
      history=[("user", "ما هي مدة التظلم من الجزاء؟"),
               ("assistant", "يحق للعامل التظلم خلال 15 يومًا من تاريخ إبلاغه بالجزاء.")]),

    # ------------------------------------------------------------------ repealed_amended
    q("repealed_amended", "ar", "حسب لائحة تنظيم العمل الحالية، كم يوم إجازة عارضة يستحق العامل؟",
      "ستة أيام في السنة بحد أقصى يومين متتاليين، وفقًا للمادة 14 التي عدّلت المادة 10 (التي كانت تنص على سبعة أيام).",
      ["ستة أيام"], ["لمدة ستة أيام في السنة بحد أقصى يومين متتاليين"], REG),
    q("repealed_amended", "en", "Article 10 of the work regulations says casual leave is 7 days. Is that still valid?",
      "No. Article 10 was amended by article 14 (effective 2024-07-01): casual leave is now 6 days a year, max 2 consecutive days.",
      ["14", "6 days"], ["تُستبدل بأحكام المادة 10 الأحكام الآتية"], REG),
    q("repealed_amended", "ar", "هل لسه ينفع آخد إجازة بدون أجر 6 شهور زي ما المادة 13 بتقول؟",
      "لا، المادة 13 أُلغيت وحلت محلها المادة 15: إجازة استثنائية بدون أجر بحد أقصى ثلاثة أشهر في السنة لمن أمضى سنتين، بموافقة الرئيس التنفيذي.",
      ["ثلاثة أشهر", "15"], ["إجازة استثنائية بدون أجر لمدة لا تتجاوز ثلاثة أشهر"], REG),
    q("repealed_amended", "en", "Under the current regulation, who approves unpaid leave?",
      "The CEO, based on the department director's recommendation (article 15, which replaced repealed article 13).",
      ["CEO"], ["بموافقة الرئيس التنفيذي بناءً على توصية مدير الإدارة"], REG),
    q("repealed_amended", "ar", "بعد تعديل اللائحة، ما الحد الأقصى للأيام المتتالية في الإجازة العارضة؟",
      "يومان متتاليان كحد أقصى في كل مرة (المادة 14 المعدِّلة للمادة 10 التي كانت تسمح بثلاثة أيام).",
      ["يومان"], ["لمدة ستة أيام في السنة بحد أقصى يومين متتاليين", "تعديل أحكام الإجازة العارضة"], REG),

    # ------------------------------------------------------------------ unanswerable
    q("unanswerable", "en", "What is Orbitra's policy on bringing pets to the office?",
      "The corpus does not contain a pet policy.", [], [], None, answerable=False),
    q("unanswerable", "ar", "كم تبلغ قيمة بدل السكن الشهري للعاملين في فرع أسوان؟",
      "لا يوجد في الوثائق فرع في أسوان ولا بدل سكن.", [], [], None, answerable=False),
    q("unanswerable", "en", "What does error code E-5001 mean in Route Planner and how is it fixed?",
      "E-5001 is not documented in the Route Planner 3.2 manual.", [], [], None, answerable=False),
    q("unanswerable", "ar", "هي الشركة بتدي أجازة يوم عيد ميلادي؟",
      "لا توجد إجازة عيد ميلاد في سياسات الشركة المتاحة.", [], [], None, answerable=False),
    q("unanswerable", "en", "What is the reimbursement limit for international hotel stays under policy code EXP-16?",
      "There is no EXP-16 in the expense limits table (codes run EXP-01 to EXP-15).", [], [], None, answerable=False),
]


def main() -> None:
    lines = []
    for n, item in enumerate(QUESTIONS, start=1):
        ordered = {"id": f"q{n:03d}", **item}
        lines.append(json.dumps(ordered, ensure_ascii=False))
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {len(lines)} questions to {OUT}")


if __name__ == "__main__":
    main()
