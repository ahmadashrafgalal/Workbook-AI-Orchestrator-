"""Generate corpus/product-manual-en.pdf (fictional "Orbitra Route Planner 3.2" user manual).

Latin text only (reportlab core fonts). Multi-page, with section headings, an error
code reference, system requirements and keyboard shortcuts.

Usage:
    python tools/build_pdf.py
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "corpus" / "product-manual-en.pdf"

styles = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=17, spaceAfter=8, textColor=colors.HexColor("#0b4f8a"))
H2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=13, spaceBefore=8, spaceAfter=4)
H3 = ParagraphStyle("H3", parent=styles["Heading3"], fontSize=11, spaceBefore=6, spaceAfter=2)
BODY = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=10, leading=14, alignment=TA_LEFT)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=8.5, textColor=colors.grey)


def p(text: str) -> Paragraph:
    return Paragraph(text, BODY)


def bullets(items: list[str]) -> ListFlowable:
    return ListFlowable([ListItem(p(i), leftIndent=12) for i in items], bulletType="bullet", start="-", leftIndent=12)


def table(rows: list[list[str]], widths: list[float]) -> Table:
    t = Table(rows, colWidths=widths)
    t.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e3e8ef")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return t


# Error code reference: (code, title, cause, fix-steps)
ERRORS = [
    ("E-1042", "Map tile cache corrupted",
     "The local map tile cache was damaged, usually after an interrupted update or a full disk.",
     ["Close all open plans.",
      "Open Tools > Options > Map Cache and click Purge Cache.",
      "Restart Route Planner; tiles are downloaded again on first use (about 1.2 GB for Greater Cairo)."]),
    ("E-1043", "Map tile cache location not writable",
     "The cache folder is read-only or located on a disconnected network drive.",
     ["Open Tools > Options > Map Cache and choose a local folder.",
      "Make sure the folder has at least 4 GB of free space.",
      "Do not purge the cache; simply change the location and restart."]),
    ("E-2210", "Vehicle capacity exceeded",
     "The total weight or volume of the stops assigned to a vehicle exceeds its configured capacity.",
     ["Open the Vehicle panel and check the capacity in kg and cubic metres.",
      "Split the route with Ctrl+Shift+S or assign a larger vehicle class.",
      "Re-run optimization with Ctrl+Shift+R."]),
    ("E-2211", "Vehicle shift length exceeded",
     "The planned route is longer than the driver shift defined for the vehicle (default 9 hours).",
     ["Reduce the number of stops or extend the shift in Fleet Settings.",
      "Routes longer than 11 hours cannot be saved even with an override."]),
    ("E-3005", "License server unreachable",
     "Route Planner cannot contact the floating license server.",
     ["Check that TCP port 27015 is open to the license server.",
      "Verify the server address in Help > License > Server Settings.",
      "Offline grace period: the application keeps working for 72 hours."]),
    ("W-0301", "Time window conflict",
     "A stop cannot be reached within its delivery time window with the current sequence.",
     ["Review the highlighted stop in the itinerary (shown in amber).",
      "Widen the time window or move the stop with Ctrl+Up / Ctrl+Down.",
      "Warnings do not block saving; the plan is saved with a W flag."]),
    ("W-0302", "Driver break not scheduled",
     "No mandatory break was scheduled for a route longer than 4.5 hours of driving.",
     ["Enable Insert Breaks Automatically in Fleet Settings, or",
      "add a 45-minute break manually with the Insert Break command (B)."]),
    ("W-0415", "Geocoding confidence low",
     "An address was matched with confidence below 80 percent.",
     ["Open the stop and confirm the pin location on the map.",
      "Correct the district or landmark field and press F5 to geocode again."]),
]

SHORTCUTS = [
    ["Shortcut", "Action"],
    ["Ctrl+N", "Create a new route plan"],
    ["Ctrl+O", "Open an existing plan"],
    ["Ctrl+Shift+R", "Run route optimization"],
    ["Ctrl+Shift+S", "Split the selected route"],
    ["Ctrl+L", "Lock the selected stop in its position"],
    ["Ctrl+Up / Ctrl+Down", "Move the selected stop up or down"],
    ["F5", "Re-geocode the selected address"],
    ["F7", "Recalculate ETAs for all routes"],
    ["F9", "Toggle live traffic layer"],
    ["B", "Insert a driver break after the selected stop"],
    ["Ctrl+E", "Export the plan to the driver mobile app"],
    ["Ctrl+P", "Print driver manifests"],
]


def build() -> Path:
    s: list = []

    # Cover
    s += [
        Spacer(1, 3 * cm),
        Paragraph("Orbitra Route Planner 3.2", ParagraphStyle("T", parent=H1, fontSize=26)),
        Spacer(1, 0.4 * cm),
        Paragraph("User Manual", ParagraphStyle("ST", parent=H2, fontSize=16)),
        Spacer(1, 0.6 * cm),
        p("Document code: ORP-UM-32. Release date: 10 September 2024."),
        p("Applies to Route Planner 3.2.0 to 3.2.4 (desktop edition)."),
        p("Orbitra Systems, Cairo - Maadi. Classification: Internal."),
        PageBreak(),
    ]

    # 1. Introduction
    s += [
        Paragraph("1. Introduction", H1),
        p("Orbitra Route Planner is a desktop application for planning and optimizing delivery routes for "
          "mixed vehicle fleets. Dispatchers use it to import daily orders, assign them to vehicles, "
          "optimize stop sequences against time windows and capacities, and publish the final routes to "
          "drivers through the Orbitra Driver mobile app."),
        p("Version 3.2 introduces multi-depot planning, live traffic for Greater Cairo and Alexandria, "
          "automatic driver break insertion, and a faster optimization engine that plans up to 2,500 stops "
          "in under 90 seconds on recommended hardware."),
        Paragraph("1.1 Who should read this manual", H2),
        p("This manual is written for dispatchers, fleet supervisors and IT administrators. Dispatchers "
          "should read sections 3 to 5. Administrators should read sections 2, 3 and 9."),
        Paragraph("1.2 What is new in 3.2", H2),
        bullets([
            "Multi-depot planning: up to 8 depots in one plan.",
            "Live traffic layer refreshed every 5 minutes (toggle with F9).",
            "Automatic driver breaks to reduce W-0302 warnings.",
            "Export to the driver app with a single shortcut (Ctrl+E).",
            "New error codes for the map cache (E-1042, E-1043).",
        ]),
    ]

    # 2. System requirements
    s += [
        Paragraph("2. System Requirements", H1),
        p("Route Planner 3.2 runs on 64-bit Windows only. Check the table below before installing."),
        Spacer(1, 0.2 * cm),
        table([
            ["Component", "Minimum", "Recommended"],
            ["Operating system", "Windows 10 64-bit (22H2)", "Windows 11 64-bit"],
            ["Processor", "4 cores, 2.4 GHz", "8 cores, 3.0 GHz"],
            ["Memory (RAM)", "8 GB", "16 GB"],
            ["Free disk space", "4 GB", "20 GB SSD"],
            ["Display", "1600 x 900", "1920 x 1080 or higher"],
            [".NET runtime", "8.0", "8.0 (latest patch)"],
            ["Network", "10 Mbps", "50 Mbps for live traffic"],
        ], [4.5 * cm, 5 * cm, 5 * cm]),
        Spacer(1, 0.3 * cm),
        p("macOS and Linux are not supported. The application can run on a virtual desktop if the virtual "
          "machine is assigned at least 4 virtual CPUs and 12 GB of memory."),
        Paragraph("2.1 Network ports", H2),
        bullets([
            "TCP 443 to maps.orbitra.example for map tiles and live traffic.",
            "TCP 27015 to the floating license server.",
            "TCP 8443 to the Orbitra Driver publishing service.",
        ]),
        PageBreak(),
    ]

    # 3. Installation and licensing
    s += [
        Paragraph("3. Installation and Licensing", H1),
        Paragraph("3.1 Installing", H2),
        p("Install Route Planner from the Orbitra Software Center. Administrators can deploy the MSI package "
          "silently with the command shown below. A restart is not required."),
        p("<font face='Courier'>msiexec /i ORP-3.2.4.msi /qn LICENSESERVER=lic01</font>"),
        Paragraph("3.2 Licensing", H2),
        p("Route Planner uses floating licenses. One license is consumed per running instance and released "
          "when the application closes or after 30 minutes of inactivity. If the license server cannot be "
          "reached, the application continues in offline mode for 72 hours and shows error E-3005."),
        p("To view license details open Help > License. Contact licensing@orbitra.example to request "
          "additional seats."),
        Paragraph("3.3 Upgrading from 3.1", H2),
        p("Plans created in version 3.1 open automatically in 3.2. Plans created in version 2.x must be "
          "converted with File > Import Legacy Plan. After the upgrade, the map cache is rebuilt; if the "
          "rebuild is interrupted you may see error E-1042 (see section 6)."),
    ]

    # 4. Planning routes
    s += [
        Paragraph("4. Planning Routes", H1),
        Paragraph("4.1 Importing orders", H2),
        p("Orders can be imported from CSV or Excel files, or synchronised from the Orbitra Order Hub. "
          "Each order must include an address, a weight in kilograms, and optionally a volume and a "
          "delivery time window. Up to 10,000 orders can be imported in a single batch."),
        Paragraph("4.2 Configuring vehicles", H2),
        p("Open the Vehicle panel to define vehicle classes. For each class set the capacity in kilograms "
          "and cubic metres, the cost per kilometre, the depot and the driver shift length. The default "
          "shift length is 9 hours."),
        Paragraph("4.3 Running optimization", H2),
        p("Press Ctrl+Shift+R to run the optimization. The engine respects capacities, time windows, "
          "driver breaks and locked stops. Locked stops (Ctrl+L) keep their position in the sequence. "
          "Optimization results are shown with a cost summary: total distance, total duration, number "
          "of vehicles used and the number of warnings."),
        Paragraph("4.4 Reviewing and adjusting", H2),
        p("Stops with warnings are shown in amber, errors in red. Drag stops between routes on the map or "
          "use Ctrl+Up and Ctrl+Down in the itinerary. Press F7 to recalculate ETAs after manual changes."),
        Paragraph("4.5 Publishing to drivers", H2),
        p("When the plan is final, press Ctrl+E to export routes to the Orbitra Driver mobile app. Drivers "
          "receive their routes within 2 minutes. A published plan is locked; to change it, unpublish it "
          "first from the Plan menu."),
        PageBreak(),
    ]

    # 5. Keyboard shortcuts
    s += [
        Paragraph("5. Keyboard Shortcuts", H1),
        p("The following shortcuts are available in the planning workspace."),
        Spacer(1, 0.2 * cm),
        table(SHORTCUTS, [5 * cm, 9.5 * cm]),
        Spacer(1, 0.3 * cm),
        p("Shortcuts can be customised in Tools > Options > Keyboard. Custom shortcuts are stored per user."),
    ]

    # 6. Error codes
    s += [
        Paragraph("6. Error and Warning Codes", H1),
        p("Codes starting with E are errors: the operation is stopped until the problem is fixed. Codes "
          "starting with W are warnings: the plan can still be saved. All codes are written to the "
          "application log in %LOCALAPPDATA%\\Orbitra\\RoutePlanner\\logs."),
    ]
    for code, title, cause, steps in ERRORS:
        s.append(Paragraph(f"{code}: {title}", H3))
        s.append(p(f"Cause: {cause}"))
        s.append(p("Fix:"))
        s.append(ListFlowable([ListItem(p(x), leftIndent=12) for x in steps], bulletType="1", leftIndent=14))
    s.append(PageBreak())

    # 7. Reports and driver app
    s += [
        Paragraph("7. Reports and the Driver App", H1),
        Paragraph("7.1 Standard reports", H2),
        p("Route Planner includes six standard reports, available from the Reports menu: Route Summary, "
          "Driver Manifest, Vehicle Utilisation, Time Window Compliance, Cost per Stop and Exceptions. "
          "Reports can be exported to PDF or Excel, and scheduled reports are e-mailed at 06:00 each day."),
        p("The Vehicle Utilisation report highlights vehicles loaded below 60 percent of capacity, which "
          "usually indicates that routes can be merged. The Time Window Compliance report compares planned "
          "and actual arrival times reported by the Orbitra Driver app."),
        Paragraph("7.2 Orbitra Driver app", H2),
        p("Drivers use the Orbitra Driver app on Android 11 or later. The app downloads the route, provides "
          "turn-by-turn navigation and collects proof of delivery: a signature, a photo, or a one-time "
          "code sent to the recipient by SMS. Proof of delivery is synchronised back to Route Planner every "
          "60 seconds when the phone has a data connection, and stored on the phone for up to 7 days when "
          "offline."),
        p("If a driver cannot complete a stop, the driver selects a failure reason such as Customer Absent, "
          "Address Not Found or Refused. Failed stops appear in the Exceptions report and can be re-planned "
          "for the next day with a single click."),
        Paragraph("7.3 Live tracking", H2),
        p("Dispatchers can follow vehicles on the live map. Vehicle positions are refreshed every 30 seconds. "
          "A vehicle that has not reported its position for more than 10 minutes is shown in grey, and an "
          "alert is raised if a vehicle deviates more than 2 km from its planned route."),
    ]

    # 8. Troubleshooting
    s += [
        Paragraph("8. Troubleshooting Tips", H1),
        bullets([
            "Optimization is slow: close other plans, enable live traffic only when needed, and check that the machine has 16 GB of RAM.",
            "Map shows grey tiles: check the connection to maps.orbitra.example; if tiles stay grey, see E-1042.",
            "Routes are not received by drivers: confirm that port 8443 is open and that the plan is published.",
            "Addresses are placed in the wrong district: add a landmark to the address and re-geocode with F5.",
            "The application starts in offline mode: the license server is unreachable; see E-3005.",
        ]),
        p("If the problem persists, collect the logs and contact the Service Desk as described in section 9."),
        PageBreak(),
    ]

    # 9. Administration
    s += [
        Paragraph("9. Administration and Support", H1),
        Paragraph("9.1 Backups", H2),
        p("Plans are stored in the shared plan repository and backed up every night at 02:00 Cairo time. "
          "Deleted plans can be restored from the Plan menu for 30 days."),
        Paragraph("9.2 Logs", H2),
        p("Logs rotate daily and are kept for 14 days. When opening a support ticket, attach the logs from "
          "the day the problem occurred and the plan file."),
        Paragraph("9.3 Getting help", H2),
        p("For product problems contact the IT Service Desk on extension 4357 or open a ticket in the "
          "Orbitra Portal under the category Route Planner. For licensing questions contact "
          "licensing@orbitra.example."),
        Paragraph("Appendix A. Glossary", H1),
        bullets([
            "Depot: a location where vehicles start and end their routes, such as DC-01 or DC-02.",
            "Stop: a single delivery or pickup address within a route, with its own time window and load.",
            "Time window: the period during which a stop must be served, for example 10:00 to 13:00.",
            "Locked stop: a stop whose position in the sequence is fixed and is not changed by optimization.",
            "Vehicle class: a template that defines capacity, cost per kilometre and shift length for a group of vehicles.",
            "ETA: estimated time of arrival at a stop, recalculated with F7 after manual changes.",
            "Floating license: a license that is shared between users and consumed only while the application is running.",
            "Proof of delivery (POD): the signature, photo or one-time code captured by the driver at the stop.",
            "Plan repository: the shared storage where route plans are saved, versioned and backed up nightly.",
            "Optimization cost: the weighted total of distance, duration and vehicle fixed costs that the engine minimises.",
        ]),
        p("For definitions of security terms used in this manual, refer to the Information Security Policy "
          "ITS-POL-004 published on the Orbitra Portal."),
        Spacer(1, 0.6 * cm),
        Paragraph("Copyright 2024 Orbitra Systems. Fictional document for evaluation purposes.", SMALL),
    ]

    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=A4,
        leftMargin=2.2 * cm,
        rightMargin=2.2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title="Orbitra Route Planner 3.2 - User Manual",
        author="Orbitra Systems",
        invariant=1,
    )

    def footer(canvas, doc_):  # noqa: ANN001
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.drawString(2.2 * cm, 1.2 * cm, "Orbitra Route Planner 3.2 - User Manual")
        canvas.drawRightString(A4[0] - 2.2 * cm, 1.2 * cm, f"Page {doc_.page}")
        canvas.restoreState()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.build(s, onFirstPage=footer, onLaterPages=footer)
    return OUT


if __name__ == "__main__":
    print(f"wrote {build()}")
