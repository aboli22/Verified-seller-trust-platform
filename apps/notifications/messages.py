from collections import defaultdict

STATUS_FA = {
    "VERIFIED": "تأیید شد", "REJECTED": "رد شد", "NEEDS_MORE_INFO": "نیازمند اطلاعات تکمیلی است",
    "ACTIVE": "فعال شد", "SUSPENDED": "تعلیق شد", "REVOKED": "لغو شد", "EXPIRED": "منقضی شد",
}
OUTCOME_FA = {
    "VERIFIED": "صفحه تأیید شد", "FAILED": "تأیید صفحه انجام نشد", "DISPUTE_PENDING": "صفحه در انتظار رسیدگی اختلاف است",
    "UPHELD": "شکایت وارد تشخیص داده شد", "NOT_UPHELD": "شکایت وارد تشخیص داده نشد",
    "INSUFFICIENT_EVIDENCE": "مستندات برای تصمیم کافی نبود", "ACCEPT": "اعتراض پذیرفته شد", "REJECT": "اعتراض رد شد",
    "CLAIMANT_WINS": "مالکیت صفحه به مدعی تعلق گرفت", "EXISTING_WINS": "مالکیت صفحه برای دارنده قبلی ابقا شد",
    "INVALID": "شکایت به‌دلیل ناقص یا نامعتبر بودن بسته شد",
}

TEMPLATES = {
    "VERIFICATION_DECIDED": "درخواست احراز هویت شما {status_fa}. جزئیات را در بخش درخواست‌ها ببینید.",
    "CHANNEL_REVIEWED": "بررسی صفحه {platform}/{handle}: {outcome_fa}.",
    "DISPUTE_OPENED": "برای صفحه {platform}/{handle} اختلاف مالکیت ثبت شد. لطفاً در بخش اختلاف‌ها پاسخ دهید.",
    "DISPUTE_DECIDED": "اختلاف مالکیت صفحه {platform}/{handle}: {outcome_fa}.",
    "ACTIVITY_STATUS_CHANGED": "وضعیت شناسه {identifier} {status_fa}.",
    "COMPLAINT_RECEIVED": "شکایت شما با شماره پیگیری {reference} ثبت شد.",
    "COMPLAINT_AGAINST_YOU": "یک شکایت به شماره {reference} درباره فعالیت شما در حال رسیدگی است. لطفاً پاسخ و مستندات خود را ثبت کنید.",
    "COMPLAINT_INFO_REQUESTED": "برای پرونده {reference} اطلاعات تکمیلی درخواست شده است.",
    "COMPLAINT_DECIDED": "درباره پرونده {reference} تصمیم ثبت شد: {outcome_fa}.",
    "APPEAL_FILED": "اعتراض به نتیجه پرونده {reference} ثبت شد.",
    "APPEAL_DECIDED": "نتیجه اعتراض در پرونده {reference}: {outcome_fa}.",
    "COMPLAINT_CLOSED": "پرونده {reference} بسته شد.",
}


def render(type_code: str, params: dict) -> str:
    data = defaultdict(str, params or {})
    data["status_fa"] = STATUS_FA.get(data["status"], data["status"])
    data["outcome_fa"] = OUTCOME_FA.get(data["outcome"], data["outcome"])
    return TEMPLATES.get(type_code, "اعلان جدید دارید.").format_map(data)
