export const L = {
  verification: { DRAFT: 'پیش‌نویس', PENDING_VERIFICATION: 'در انتظار بررسی', NEEDS_MORE_INFO: 'نیازمند اطلاعات تکمیلی', VERIFIED: 'تأییدشده', REJECTED: 'ردشده' },
  ownership: { UNVERIFIED: 'تأییدنشده', PENDING_REVIEW: 'در انتظار بررسی کارشناس', VERIFIED: 'تأییدشده', FAILED: 'ناموفق', EXPIRED: 'منقضی', DISPUTED: 'در اختلاف', REVOKED: 'حذف‌شده' },
  activity: { ACTIVE: 'فعال', SUSPENDED: 'تعلیق‌شده', REVOKED: 'لغوشده', EXPIRED: 'منقضی‌شده' },
  complaint: { SUBMITTED: 'ثبت‌شده', TRIAGED: 'ارزیابی‌شده', UNDER_INVESTIGATION: 'در حال رسیدگی', WAITING_FOR_EVIDENCE: 'در انتظار مستندات', DECIDED: 'تصمیم‌گیری‌شده', APPEALED: 'در اعتراض', CLOSED: 'بسته‌شده' },
  category: { NON_DELIVERY: 'عدم تحویل کالا یا خدمت', FRAUD: 'کلاهبرداری', MISLEADING_AD: 'تبلیغ گمراه‌کننده', COPIED_CERTIFICATE: 'سوءاستفاده یا جعل گواهی', OTHER: 'سایر' },
  outcome: { UPHELD: 'شکایت وارد تشخیص داده شد', NOT_UPHELD: 'شکایت وارد تشخیص داده نشد', INSUFFICIENT_EVIDENCE: 'مستندات کافی نبود', INVALID: 'نامعتبر یا ناقص' },
  platform: { INSTAGRAM: 'اینستاگرام', TELEGRAM: 'تلگرام', EITAA: 'ایتا', BALE: 'بله', RUBIKA: 'روبیکا', DIVAR: 'دیوار', WEBSITE: 'وب‌سایت', OTHER: 'سایر' },
  btype: { SHOP: 'فروشگاه', BLOGGER: 'بلاگر / تولیدکننده محتوا', SERVICE: 'خدمات', OTHER: 'سایر' },
  person: { NATURAL: 'شخص حقیقی', LEGAL: 'شخص حقوقی' },
  doc: { ID_CARD: 'تصویر کارت شناسایی', FACE_MEDIA: 'عکس یا ویدیوی چهره', BUSINESS_LICENSE: 'مجوز کسب‌وکار', AUTHORITY_LETTER: 'مدرک نمایندگی', COMPLAINT_EVIDENCE: 'مستند شکایت', OTHER: 'سایر' },
  role: { PUBLIC_USER: 'کاربر', OWNER: 'مالک کسب‌وکار', ID_REVIEWER: 'کارشناس احراز هویت', CASE_REVIEWER: 'کارشناس رسیدگی', ADMIN: 'مدیر سامانه', AUDITOR: 'ناظر' },
  account: { ACTIVE: 'فعال', LOCKED: 'قفل‌شده', DISABLED: 'غیرفعال' },
  client: { ACTIVE: 'فعال', SUSPENDED: 'تعلیق‌شده', REVOKED: 'ابطال‌شده' },
};

export const fa = (map, key) => (L[map] && L[map][key]) || key || '—';

// رنگ نشان وضعیت
export const tone = (key) => {
  if (['VERIFIED', 'ACTIVE', 'UPHELD'].includes(key)) return 'ok';
  if (['REJECTED', 'REVOKED', 'FAILED', 'LOCKED', 'DISABLED', 'INVALID'].includes(key)) return 'bad';
  if (['SUSPENDED', 'DISPUTED', 'NEEDS_MORE_INFO', 'PENDING_VERIFICATION', 'PENDING_REVIEW', 'EXPIRED', 'APPEALED', 'WAITING_FOR_EVIDENCE'].includes(key)) return 'warn';
  return '';
};

export const fmtDate = (iso) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : new Intl.DateTimeFormat('fa-IR', { dateStyle: 'medium', timeStyle: 'short' }).format(d);
};

// فقط نشانی‌های https برای لینک خارجی مجاز است
export const safeUrl = (url) => (typeof url === 'string' && url.startsWith('https://') ? url : null);
