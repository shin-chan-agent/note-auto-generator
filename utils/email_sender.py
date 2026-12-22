import os
import smtplib
from email.mime.text import MIMEText
from email.utils import formatdate


def send_email(subject, body):
    """GitHub SecretsのSMTP設定を使ってHTMLメールを送信する。"""
    smtp_server = os.getenv("SMTP_SERVER")
    smtp_port_text = os.getenv("SMTP_PORT")
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")
    sender_email = os.getenv("SENDER_EMAIL")
    recipient_email = os.getenv("RECIPIENT_EMAIL")

    required = {
        "SMTP_SERVER": smtp_server,
        "SMTP_PORT": smtp_port_text,
        "SMTP_USER": smtp_user,
        "SMTP_PASSWORD": smtp_password,
        "SENDER_EMAIL": sender_email,
        "RECIPIENT_EMAIL": recipient_email,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise RuntimeError(
            "メール送信に必要な環境変数が設定されていません: "
            + ", ".join(missing)
        )

    try:
        smtp_port = int(smtp_port_text)
    except ValueError as exc:
        raise ValueError("SMTP_PORTは数値で指定してください。") from exc

    message = MIMEText(body, "html", "utf-8")
    message["Subject"] = subject
    message["From"] = sender_email
    message["To"] = recipient_email
    message["Date"] = formatdate(localtime=True)

    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=30) as server:
            server.login(smtp_user, smtp_password)
            server.send_message(message)
    else:
        with smtplib.SMTP(smtp_server, smtp_port, timeout=30) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_user, smtp_password)
            server.send_message(message)

    return True
