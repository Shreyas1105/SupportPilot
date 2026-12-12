"""Render the stored plain-text notification for HTML-capable mail clients."""
from __future__ import annotations

import re
from html import escape
from urllib.parse import quote, urlsplit

from ..config import settings


def solution_steps(steps: list[str], sources: list[str] | None = None) -> str:
    clean = [" ".join(s.split()) for s in steps if s.strip()]
    if not clean:
        return ""
    lines = [f"{n}. {s}" for n, s in enumerate(clean, 1)]
    if sources:
        lines.append("\nSources: " + ", ".join(dict.fromkeys(sources)))
    return "\n\n" + "\n".join(lines)


def ticket_url(ticket_id: str) -> str:
    base = settings.app_url
    if not base or not ticket_id:
        return ""
    try:
        url = urlsplit(base)
    except ValueError:
        return ""
    if url.scheme not in ("https", "http") or url.hostname in (None, "localhost", "127.0.0.1", "::1", "0.0.0.0"):
        return ""
    return f"{base}/tickets/{quote(ticket_id, safe='')}"


def _button(label: str, url: str) -> str:
    return (f'<a href="{escape(url)}" style="display:inline-block;background:#462E25;color:#fff;'
            f'padding:13px 22px;border-radius:10px;font-weight:bold;text-decoration:none">{label}</a>')


def _paragraph(block: str) -> str:
    lines = block.splitlines()
    if lines and all(line.startswith(f"{n}. ") for n, line in enumerate(lines, 1)):
        rows = []
        for n, line in enumerate(lines, 1):
            rows.append(f"""<tr><td width="40" valign="top" style="padding:8px 0">
              <div style="background:#EAF1FC;color:#345A93;text-align:center;border-radius:16px;
              width:30px;line-height:30px;font-weight:bold">{n}</div></td>
              <td style="padding:10px 0;line-height:24px">{escape(line.split('. ', 1)[1])}</td></tr>""")
        return '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-bottom:16px">' + ''.join(rows) + '</table>'
    if block.startswith("Category: ") and len(lines) > 1:
        return ('<div style="background:#EAF1FC;border-radius:10px;padding:14px 18px;margin-bottom:18px">'
                + '<br>'.join(escape(line) for line in lines) + '</div>')
    if lines and lines[0] in ("WINS", "RISKS", "WHAT PEOPLE ASKED ABOUT"):
        return f'<strong style="color:#345A93;font-size:13px">{lines[0]}</strong>' + _paragraph("\n".join(lines[1:]))
    style = "font-size:13px;color:#705F58;" if block.startswith("Sources:") else ""
    return f'<p style="margin:0 0 16px;{style}">{escape(block).replace(chr(10), "<br>")}</p>'


def render_email(subject: str, body: str, ticket_id: str | None = None) -> str:
    """Use only application-generated links for actions. Escape all message content."""
    title = subject
    label = "Account"
    action = ""
    text = body.strip().removesuffix("- SupportPilot").strip()
    if ticket_id:
        title = subject.removeprefix(f"[{ticket_id}] ")
        label = ticket_id
        link = ticket_url(ticket_id)
        if link:
            text = text.removesuffix(f"Open the ticket: {link}").strip()
            action = _button("View ticket", link)
        else:
            action = (f'<div style="font-size:14px;color:#345A93">Open SupportPilot and search for '
                      f'<strong>{escape(ticket_id)}</strong> in Tickets.</div>')
    elif subject.startswith("SupportPilot weekly summary"):
        label = "Weekly report"
    elif subject.startswith("Role request:"):
        label = "Access request"
    else:
        auth = {"Confirm your SupportPilot email": ("verify-email", "Confirm email"),
                "Reset your SupportPilot password": ("reset-password", "Reset password")}
        if subject in auth:
            path, caption = auth[subject]
            prefix = f"{settings.app_url or 'http://localhost:5173'}/{path}?token="
            for line in text.splitlines():
                if line.startswith(prefix) and re.fullmatch(r"[\w-]+", line[len(prefix):]) and line.startswith(("https://", "http://")):
                    action = _button(caption, line)
                    text = text.replace("\n" + line, "").replace("here:", "using the button below.").replace("address:", "address.")
                    break
    content = "".join(_paragraph(p) for p in text.split("\n\n") if p)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1"></head>
    <body style="margin:0;background:#F7ECE6;color:#462E25;font:16px/1.55 Arial,sans-serif">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" bgcolor="#F7ECE6">
    <tr><td align="center" style="padding:28px 12px">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" bgcolor="#FFFFFF"
     style="max-width:600px;border-radius:18px;text-align:left;overflow-wrap:anywhere">
    <tr><td bgcolor="#462E25" style="padding:20px 26px;border-radius:18px 18px 0 0;border-bottom:5px solid #6089C9">
      <strong style="font-size:22px;color:#F7ECE6">Support<span style="color:#BBD4FF">Pilot</span></strong>
    </td></tr>
    <tr><td style="padding:26px;color:#462E25">
      <span style="font-size:12px;font-weight:bold;letter-spacing:1px;color:#345A93;text-transform:uppercase">{escape(label)}</span>
      <h1 style="font-size:24px;line-height:1.24;margin:8px 0 22px">{escape(title)}</h1>
      {content}{action}
    </td></tr>
    <tr><td style="border-top:1px solid #E8DAD2;padding:16px 26px;color:#705F58;font-size:13px">
      SupportPilot &nbsp;&middot;&nbsp; IT support</td></tr></table></td></tr></table></body></html>"""
