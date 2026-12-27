"""Draws the one-page integration design."""
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle

OUT = Path(__file__).resolve().parent.parent / "docs" / "integration_design.pdf"
W, H = A4
M = 30
NAVY, PALE = colors.HexColor("#14365c"), colors.HexColor("#eaf1f8")
CELL = ParagraphStyle("cell", fontName="Helvetica", fontSize=7.4, leading=9)
HEAD = ParagraphStyle("head", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white)

c = canvas.Canvas(str(OUT), pagesize=A4)


def box(x, y, w, h, title, *lines):
    c.setFillColor(PALE)
    c.setStrokeColor(NAVY)
    c.roundRect(x, y, w, h, 5, fill=1)
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawCentredString(x + w / 2, y + h - 13, title)
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 7)
    for i, line in enumerate(lines):
        c.drawCentredString(x + w / 2, y + h - 24 - i * 9, line)


def arrow(x1, y1, x2, y2, label="", dx=0, dy=4):
    import math
    c.setStrokeColor(NAVY)
    c.setFillColor(NAVY)
    c.line(x1, y1, x2, y2)
    angle = math.atan2(y2 - y1, x2 - x1)
    head = c.beginPath()
    head.moveTo(x2, y2)
    for side in (2.7, -2.7):
        head.lineTo(x2 + 6 * math.cos(angle + side), y2 + 6 * math.sin(angle + side))
    head.close()
    c.drawPath(head, fill=1, stroke=0)
    c.setFont("Helvetica", 6.8)
    c.drawCentredString((x1 + x2) / 2 + dx, (y1 + y2) / 2 + dy, label)


def table(title, rows, widths, y):
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(M, y, title)
    data = [[Paragraph(v, HEAD if i == 0 else CELL) for v in row] for i, row in enumerate(rows)]
    t = Table(data, colWidths=widths)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9fb3c8")),
                           ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    _, height = t.wrapOn(c, W - 2 * M, y)
    t.drawOn(c, M, y - 6 - height)
    return y - 6 - height - 18


c.setFillColor(NAVY)
c.setFont("Helvetica-Bold", 15)
c.drawString(M, H - 34, "Integration design: voice confirmation on an existing booking platform")

box(30, 700, 135, 60, "Booking platform", "owns bookings and", "technician calendar")
box(230, 700, 135, 60, "Agent service", "API + job queue + workers", "running the LangGraph")
box(430, 700, 135, 60, "Telephony", "Twilio / Exotel", "IVR keys and speech")
box(30, 605, 135, 55, "Staff dashboard", "human handoff queue", "urgent cases first")
box(230, 605, 135, 55, "PostgreSQL + MongoDB", "state, schedule, outbox", "transcripts, decision logs")
box(430, 605, 135, 55, "Model + speech", "LLM, speech to text,", "LangSmith traces")
arrow(165, 742, 230, 742, "webhooks")
arrow(230, 718, 165, 718, "REST updates", dy=-10)
arrow(365, 742, 430, 742, "place call")
arrow(430, 718, 365, 718, "call events", dy=-10)
arrow(297, 700, 297, 660, "read / write", dx=30)
arrow(345, 700, 448, 660, "extract, answer", dx=22)
arrow(250, 700, 130, 660, "tickets", dx=-10)

y = table("APIs and webhooks", [
    ["Direction", "Endpoint", "Purpose"],
    ["Platform to agent", "POST /webhooks/booking (created, changed, cancelled)",
     "Keep tomorrow's list current; signed, de-duplicated by event_id"],
    ["Cron to agent", "POST /campaigns {date}", "Start the evening calls, only inside allowed calling hours"],
    ["Agent to telephony", "POST /calls (to, callback URL, idempotency key)", "Dial one customer"],
    ["Telephony to agent", "POST /webhooks/call-status, /webhooks/gather",
     "Answered / no answer / busy; key or speech. Verify signature"],
    ["Agent to platform", "PATCH /visits/{id} (If-Match: version)",
     "Confirm, cancel or move; rejected if the booking changed meanwhile"],
    ["Agent to platform", "GET /slots?date=, POST /slot-holds", "Check and reserve capacity atomically"],
    ["Staff to agent", "POST /handoffs/{id}/resolve", "Resumes the paused graph (LangGraph Command)"],
], [92, 190, 253], 578)

y = table("Database tables", [
    ["Table / collection", "Key fields and rule"],
    ["customers, visits, technicians, waiting_list", "visits.external_id and version link to the platform; customers.do_not_call"],
    ["schedule", "UNIQUE(technician_id, date, slot) and UNIQUE(visit_id) for non-released rows"],
    ["call_responses", "Every attempt: key, wrong key, no input, no answer, blocked"],
    ["webhook_events, outbox (new)", "UNIQUE(event_id) for inbound; outbound updates retried until acknowledged"],
    ["handoffs (new)", "reason, priority, owner, status, due time"],
    ["MongoDB: transcripts, extractions, decision_logs", "Keyed by run_id and visit_id; expire after a set retention period"],
], [190, 345], y)

table("Failure handling", [
    ["Failure", "Response"],
    ["No answer or busy", "Retry once after 30 minutes, then staff queue; slot stays held"],
    ["Telephony API down", "Exponential backoff with jitter; circuit breaker; export the call list to staff by a cut-off time"],
    ["Model or speech timeout / invalid output", "Retry, then hand off. Keyword safety and opt-out rules run without the model"],
    ["Duplicate or out-of-order webhook", "Ignore repeated event_id; compare booking version before applying"],
    ["Booking platform update fails", "Keep in outbox and retry; alert if still pending; nightly reconciliation"],
    ["Two workers take one slot", "Unique index rejects the second; it offers another slot or hands off"],
    ["Worker crashes mid-call", "Durable Postgres checkpointer (the demo uses memory) and idempotent writes"],
    ["Urgent safety report", "Page on-call staff at once, not the normal queue; escalate if unacknowledged"],
    ["Privacy and consent", "Call only with consent; honour opt-out everywhere; mask phone numbers in logs and traces"],
], [165, 370], y)
c.showPage()
c.save()
print(OUT)
