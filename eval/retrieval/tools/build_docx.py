"""Generate corpus/it-security-policy-en.docx (fictional Orbitra Systems IT security policy).

Uses real Word heading styles (Title, Heading 1, Heading 2) and one table so that
parsers that rely on paragraph styles / table extraction can be evaluated.

Usage:
    python tools/build_docx.py
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "corpus" / "it-security-policy-en.docx"

# Each entry: ("h1"|"h2"|"p"|"bullet"|"table", payload)
CONTENT: list[tuple[str, object]] = [
    ("h1", "1. Purpose and Scope"),
    ("p", "This Information Security Policy (document ITS-POL-004, version 3.1, effective 1 March 2024) "
          "defines the minimum security controls that protect the information assets of Orbitra Systems. "
          "It applies to all employees, contractors, interns and third-party service providers who access "
          "Orbitra networks, applications, devices or data, whether on company premises, at distribution "
          "centers, or while working remotely."),
    ("p", "The policy is owned by the Chief Information Security Officer (CISO) and is reviewed at least once "
          "every 12 months. Exceptions must be requested through the Security Exception form SEC-EX-02 and "
          "approved by the CISO; approved exceptions are valid for a maximum of 90 days."),
    ("h2", "1.1 Definitions"),
    ("bullet", "Information asset: any data, system, application or device that stores, processes or transmits Orbitra information."),
    ("bullet", "Security Operations Center (SOC): the internal team that monitors, triages and responds to security events 24/7."),
    ("bullet", "Privileged account: any account with administrative rights on servers, databases, network devices or cloud consoles."),
    ("bullet", "Removable media: USB drives, external hard disks, memory cards and any portable storage device."),

    ("h1", "2. Password and Account Management"),
    ("h2", "2.1 Password Requirements"),
    ("p", "All user passwords must be at least 14 characters long and must contain characters from at least "
          "three of the following four groups: uppercase letters, lowercase letters, digits and special "
          "characters. Passphrases made of four or more unrelated words are encouraged."),
    ("p", "Passwords must be changed every 180 days. The system remembers the last 12 passwords, and none of "
          "them may be reused. Passwords must never be shared, written down in clear text, or stored in "
          "browsers on shared computers. The approved password manager is Orbitra Vault."),
    ("p", "Privileged accounts are subject to stricter rules: a minimum length of 20 characters, rotation "
          "every 90 days, and check-out through the privileged access management system for each session."),
    ("h2", "2.2 Account Lockout"),
    ("p", "An account is locked automatically after 5 consecutive failed login attempts. The lockout lasts "
          "30 minutes, after which the account unlocks automatically. Repeated lockouts within 24 hours are "
          "reported to the SOC for investigation."),
    ("h2", "2.3 Account Lifecycle"),
    ("p", "Accounts for new joiners are created only after HR confirms the start date in the HR system. "
          "Accounts of leavers are disabled within 4 hours of the termination time communicated by HR, and "
          "deleted after 90 days. Contractor accounts expire automatically on the end date of the work order. "
          "Line managers must review the access rights of their team members every quarter."),

    ("h1", "3. Multi-Factor Authentication (MFA)"),
    ("p", "Multi-factor authentication is mandatory for email, the Orbitra Portal, VPN access, all cloud "
          "consoles and every privileged account. MFA must be enabled within 3 working days of account creation."),
    ("p", "Approved second factors are the Orbitra Authenticator mobile app (push notification with number "
          "matching) and FIDO2 hardware security keys. SMS and voice-call codes are not accepted as a second "
          "factor, except as a temporary fallback of up to 7 days approved by the Service Desk."),
    ("p", "Privileged accounts must use a FIDO2 hardware security key; app-based push approval is not "
          "sufficient for administrative access. Users must never approve an MFA prompt they did not initiate "
          "and must report unexpected prompts to the SOC immediately as a suspected incident."),

    ("h1", "4. Remote Access and VPN"),
    ("p", "Remote access to internal systems is permitted only through the approved OrbiGate VPN client "
          "installed on company-managed devices. Personal devices may access email and the Orbitra Portal "
          "through the web only, and may not connect to the VPN."),
    ("bullet", "Split tunneling is disabled: all traffic is routed through the corporate gateway while the VPN is connected."),
    ("bullet", "VPN sessions are disconnected automatically after 12 hours, or after 30 minutes of inactivity."),
    ("bullet", "Connecting to the VPN from public Wi-Fi is allowed, but handling Restricted data over public networks is prohibited."),
    ("bullet", "VPN access from outside Egypt requires a travel notification submitted to the Service Desk at least 3 working days before departure."),

    ("h1", "5. Device Security and Encryption"),
    ("h2", "5.1 Full-Disk Encryption"),
    ("p", "All company laptops and desktops must use full-disk encryption with AES-256. Encryption is enforced "
          "by the endpoint management platform, and devices that report as unencrypted for more than 24 hours "
          "are blocked from the network until remediated. Recovery keys are escrowed centrally and are never "
          "given to end users by email."),
    ("h2", "5.2 Mobile Devices"),
    ("p", "Mobile phones that access company email must be enrolled in mobile device management, protected by "
          "a PIN of at least 6 digits or biometrics, and set to auto-lock after 2 minutes of inactivity. "
          "A device is remotely wiped after 10 failed unlock attempts or when reported lost."),
    ("h2", "5.3 Removable Media"),
    ("p", "Writing to USB storage devices is blocked by default. Business exceptions require approval from the "
          "department director and the CISO, and only encrypted Orbitra-issued USB drives may be used. "
          "Restricted data must never be copied to removable media."),
    ("h2", "5.4 Screen Lock and Clean Desk"),
    ("p", "Workstations lock automatically after 10 minutes of inactivity. Users must lock their screens "
          "(Windows key + L) whenever they leave their desk, and printed Confidential or Restricted documents "
          "must be stored in locked cabinets at the end of the working day."),

    ("h1", "6. Data Classification"),
    ("p", "Every information asset must be assigned one of four classification levels by its data owner: "
          "Public, Internal, Confidential or Restricted. When in doubt, information is treated as Internal "
          "until classified. Documents must carry their classification label in the header or footer."),
    ("bullet", "Public: information approved for release to the general public, such as published marketing material and job advertisements."),
    ("bullet", "Internal: day-to-day business information intended for employees, such as internal procedures and the employee FAQ."),
    ("bullet", "Confidential: sensitive business information such as customer contracts, pricing models, route optimisation algorithms and employee performance records."),
    ("bullet", "Restricted: the most sensitive information, including payroll data, national ID copies, encryption keys, credentials and unreleased financial results."),
    ("p", "The handling rules for each classification level are summarised in Table 1."),
    ("table", [
        ["Classification", "Storage", "Sharing", "Disposal"],
        ["Public", "Any approved company system", "No restrictions", "Standard deletion"],
        ["Internal", "Company systems only; no personal cloud storage", "Employees and contractors with a business need", "Standard deletion; paper in recycling bins"],
        ["Confidential", "Encrypted company systems with access control lists", "Named recipients only; external sharing requires an NDA", "Secure deletion; paper shredded"],
        ["Restricted", "Encrypted storage in approved systems only; never on removable media", "Named individuals with data owner approval; encrypted email only", "Cryptographic erasure; cross-cut shredding with certificate"],
    ]),
    ("p", "Table 1: Classification levels and handling rules."),

    ("h1", "7. Incident Reporting and Response"),
    ("h2", "7.1 What Must Be Reported"),
    ("p", "Users must report any suspected or confirmed security incident, including phishing emails that were "
          "clicked, lost or stolen devices, malware alerts, unexpected MFA prompts, unauthorised access to data, "
          "and accidental sending of Confidential or Restricted information to the wrong recipient."),
    ("h2", "7.2 Reporting Timeline and Channels"),
    ("p", "All security incidents must be reported within 4 hours of discovery to the Security Operations Center "
          "at soc@orbitra.example or through the internal security hotline on extension 7777. Incidents involving "
          "Restricted data or customer personal data must additionally be escalated by the SOC to the CISO within "
          "1 hour of triage."),
    ("p", "Suspicious emails should be reported with the Report Phishing button in the mail client rather than "
          "forwarded. Users must not attempt to investigate, delete evidence or contact the suspected attacker."),
    ("h2", "7.3 Severity Levels"),
    ("bullet", "SEV-1 (Critical): active compromise or data breach involving Restricted data. Response starts within 15 minutes."),
    ("bullet", "SEV-2 (High): confirmed malware or account takeover without known data loss. Response starts within 1 hour."),
    ("bullet", "SEV-3 (Medium): policy violations and blocked attacks. Response starts within 1 working day."),
    ("h2", "7.4 Post-Incident Review"),
    ("p", "A post-incident review is held within 10 working days of closing every SEV-1 and SEV-2 incident. "
          "Lessons learned are tracked as corrective actions in the risk register."),

    ("h1", "8. Email and Messaging Security"),
    ("p", "Corporate email is protected by attachment sandboxing and link rewriting. Emails from external "
          "senders are tagged with an [EXTERNAL] banner. Automatic forwarding of corporate email to personal "
          "mailboxes is blocked and must not be configured through mail rules."),
    ("p", "Confidential information may be sent to external parties only through encrypted email or the "
          "Orbitra Secure Share portal, where links expire after 14 days by default. Restricted information "
          "must never be sent through instant messaging tools, including the approved corporate chat."),

    ("h1", "9. Backup and Recovery"),
    ("p", "Business-critical systems, including the Route Planner plan repository and the finance system, are "
          "backed up daily, with backups retained for 35 days and monthly copies retained for 12 months. "
          "At least one backup copy is kept offline or immutable to protect against ransomware."),
    ("p", "Restore tests are performed every quarter for each critical system. The target recovery time "
          "objective (RTO) for Tier 1 systems is 4 hours and the recovery point objective (RPO) is 1 hour. "
          "End users must store work files on approved company storage; local disks are not backed up."),

    ("h1", "10. Physical Security"),
    ("p", "Access to Orbitra offices and distribution centers is controlled by personal access cards that must "
          "be worn visibly at all times. Tailgating is prohibited. Visitors must be registered at reception, "
          "wear a visitor badge and be escorted in all non-public areas."),
    ("p", "Server rooms and network cabinets are restricted to authorised IT staff. Access is logged and the "
          "access list is reviewed every month by the IT Infrastructure Manager. Lost access cards must be "
          "reported to Building Security within 2 hours so the card can be deactivated."),

    ("h1", "11. Third-Party and Vendor Access"),
    ("p", "Vendors that process Confidential or Restricted Orbitra data must complete a security assessment "
          "before contract signature and every 2 years thereafter. Vendor remote access is granted through a "
          "monitored jump host only, for a maximum of 30 days per approval, and all sessions are recorded."),

    ("h1", "12. Logging and Monitoring"),
    ("p", "Security logs from servers, network devices, cloud services and endpoints are forwarded to the "
          "central security information and event management platform and retained for 12 months, of which "
          "the most recent 90 days are immediately searchable. Users must not disable or tamper with "
          "endpoint protection or logging agents."),

    ("h1", "13. Acceptable Use"),
    ("p", "Company systems are provided for business purposes. Limited personal use is acceptable provided it "
          "does not interfere with work, consume excessive bandwidth or violate this policy. Using unapproved "
          "generative AI tools with Confidential or Restricted data is prohibited; only tools listed in the "
          "Approved Tools Register may be used."),

    ("h1", "14. Compliance and Enforcement"),
    ("p", "Compliance with this policy is monitored through automated controls, quarterly access reviews and "
          "annual audits. Violations are handled in accordance with the Work Regulations ORB-REG-2024 and may "
          "lead to disciplinary action up to and including termination. All staff must complete the annual "
          "security awareness training by 31 March of each year; accounts of users who have not completed the "
          "training by that date are restricted to email only until completion."),
    ("p", "Approved by the Information Security Steering Committee on 20 February 2024."),
]


def build() -> Path:
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    title = doc.add_paragraph("Orbitra Systems – Information Security Policy", style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    doc.add_paragraph("Document ITS-POL-004 | Version 3.1 | Classification: Internal")

    for kind, payload in CONTENT:
        if kind == "h1":
            doc.add_paragraph(str(payload), style="Heading 1")
        elif kind == "h2":
            doc.add_paragraph(str(payload), style="Heading 2")
        elif kind == "p":
            doc.add_paragraph(str(payload))
        elif kind == "bullet":
            doc.add_paragraph(str(payload), style="List Bullet")
        elif kind == "table":
            rows = payload  # type: ignore[assignment]
            table = doc.add_table(rows=len(rows), cols=len(rows[0]))
            table.style = "Table Grid"
            for r, row in enumerate(rows):
                for c, value in enumerate(row):
                    cell = table.cell(r, c)
                    cell.text = value
                    if r == 0:
                        for run in cell.paragraphs[0].runs:
                            run.bold = True
        else:
            raise ValueError(kind)

    # Fixed core properties so the file is reproducible in content.
    props = doc.core_properties
    props.title = "Orbitra Systems Information Security Policy"
    props.author = "Orbitra Systems – Information Security Office"
    props.subject = "ITS-POL-004"

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    return OUT


if __name__ == "__main__":
    print(f"wrote {build()}")
