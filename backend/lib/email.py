import os
import smtplib
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from backend.config import SMTP_FROM, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USE_TLS, SMTP_USER

# Matches the frontend's brand tokens (frontend/src/index.css --brutal-*) so transactional
# email doesn't look like it came from a different product.
_INDIGO = "#4f46e5"
_TEXT = "#0f172a"
_MUTED = "#64748b"
_FAINT = "#94a3b8"
_BORDER = "#e2e8f0"
_PAGE_BG = "#f7f8fc"

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# The logo is embedded inline (as a cid: attachment) rather than linked by URL, so it renders
# without depending on FRONTEND_URL being publicly reachable (e.g. in local dev). Production
# only ships frontend/dist (see Dockerfile); a dev checkout has frontend/src/public instead.
_LOGO_CANDIDATES = [
    os.path.join(_REPO_ROOT, "frontend", "dist", "logo-128.png"),
    os.path.join(_REPO_ROOT, "frontend", "src", "public", "logo-128.png"),
]


def _load_logo() -> bytes | None:
    for path in _LOGO_CANDIDATES:
        if os.path.isfile(path):
            with open(path, "rb") as f:
                return f.read()
    return None


def send_email(
    to: str, subject: str, text_body: str, html_body: str | None = None,
    inline_images: dict[str, bytes] | None = None,
) -> None:
    """Send an email (plain text, or plain text + HTML with inline cid: images), or print it
    when SMTP isn't configured (local dev) — printed rather than logged so it shows up
    without any logging configuration."""
    if not SMTP_HOST:
        print(f"\n[email:dev, SMTP_HOST unset] To: {to} | Subject: {subject}\n{text_body}\n")
        return

    if html_body:
        alt = MIMEMultipart("alternative")
        alt.attach(MIMEText(text_body, "plain"))
        alt.attach(MIMEText(html_body, "html"))
        if inline_images:
            msg = MIMEMultipart("related")
            msg.attach(alt)
            for cid, data in inline_images.items():
                image = MIMEImage(data)
                image.add_header("Content-ID", f"<{cid}>")
                image.add_header("Content-Disposition", "inline", filename=f"{cid}.png")
                msg.attach(image)
        else:
            msg = alt
    else:
        msg = MIMEText(text_body)
    msg["Subject"] = subject
    msg["From"] = SMTP_FROM
    msg["To"] = to

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
        if SMTP_USE_TLS:
            server.starttls()
        if SMTP_USER:
            server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_FROM, [to], msg.as_string())


def _magic_link_html(link: str, expiry_minutes: int, has_logo: bool) -> str:
    logo_html = (
        '<img src="cid:logo" width="40" height="40" alt="" '
        'style="display:block; margin:0 auto 12px auto; border-radius:8px;">'
        if has_logo else ""
    )
    return f"""\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Sign in to Knotbase</title>
</head>
<body style="margin:0; padding:0; background-color:{_PAGE_BG};">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:{_PAGE_BG};">
<tr><td align="center" style="padding:32px 16px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:480px; background-color:#ffffff; border:1px solid {_BORDER}; border-radius:16px; font-family:'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
<tr><td style="padding:32px 32px 24px 32px; text-align:center;">
{logo_html}
<div style="font-size:18px; font-weight:600; letter-spacing:-0.02em; color:{_TEXT};">Knotbase</div>
</td></tr>
<tr><td style="padding:0 32px;"><hr style="border:none; border-top:1px solid {_BORDER}; margin:0;"></td></tr>
<tr><td style="padding:32px; text-align:center;">
<h1 style="margin:0 0 12px 0; font-size:20px; font-weight:600; color:{_TEXT}; letter-spacing:-0.02em;">Sign in to your account</h1>
<p style="margin:0 0 24px 0; font-size:14px; line-height:1.6; color:{_MUTED};">
Click the button below to sign in to Knotbase. This link expires in {expiry_minutes} minutes and can only be used once.
</p>
<a href="{link}" style="display:inline-block; padding:12px 28px; background-color:{_INDIGO}; color:#ffffff; font-size:14px; font-weight:600; text-decoration:none; border-radius:10px;">Sign in to Knotbase</a>
<p style="margin:28px 0 0 0; font-size:12px; line-height:1.6; color:{_FAINT};">
Or copy and paste this link into your browser:<br>
<a href="{link}" style="color:{_INDIGO}; word-break:break-all;">{link}</a>
</p>
<p style="margin:24px 0 0 0; font-size:12px; line-height:1.6; color:{_FAINT};">
If you didn't request this email, you can safely ignore it — no account changes were made.
</p>
</td></tr>
</table>
</td></tr>
</table>
</body>
</html>
"""


def _magic_link_text(link: str, expiry_minutes: int) -> str:
    return (
        "Sign in to Knotbase\n\n"
        f"Click the link below to sign in:\n{link}\n\n"
        f"This link expires in {expiry_minutes} minutes and can only be used once.\n\n"
        "If you didn't request this, you can safely ignore this email."
    )


def send_magic_link_email(to: str, link: str, expiry_minutes: int) -> None:
    subject = "Your Knotbase sign-in link"
    logo_bytes = _load_logo()
    html = _magic_link_html(link, expiry_minutes, has_logo=logo_bytes is not None)
    text = _magic_link_text(link, expiry_minutes)
    inline_images = {"logo": logo_bytes} if logo_bytes else None
    send_email(to, subject, text, html, inline_images)
