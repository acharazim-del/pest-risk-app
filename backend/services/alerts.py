def send_email_alert(to_email: str, subject: str, body: str) -> None:
    print(f"[EMAIL STUB] To: {to_email} | {subject} | {body}")


def send_sms_alert(to_number: str, body: str) -> None:
    print(f"[SMS STUB] To: {to_number} | {body}")
