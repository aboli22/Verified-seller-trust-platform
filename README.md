# DCITP - بک‌اند کامل MVP (فاز 1 تا 3 + API همکاران + مدیریت کاربران)

گام 1: ورود با موبایل + کد پیامکی، نشست و توکن، نقش‌ها، ممیزی زنجیره‌ای.
گام 3 (فاز 2): کسب‌وکار، حساب‌های دیجیتال با تأیید مالکیت (کد در بیو با تأیید کارشناس، DNS برای وب‌سایت)، اختلاف مالکیت، صدور و تمدید شناسه فعالیت، وضعیت‌های تعلیق/لغو، صفحه و API عمومی استعلام، QR و لینک اختصاصی هر صفحه.
گام 4 (فاز 3): شکایت و رسیدگی (ثبت عمومی یا عضو، ارزیابی، مستندات، پاسخ طرف مقابل، تصمیم مستدل با اقدام تعلیق/لغو، اعتراض با کارشناس متفاوت، بستن خودکار)، اعلان‌های درون‌برنامه‌ای، گزارش‌های آماری و مشاهده/راستی‌آزمایی ممیزی.
گام 5: API سامانه‌های همکار (کلید هش‌شده، دسترسی محدود، سقف نرخ، فهرست IP، ابطال و چرخش، شمارش مصرف) و مدیریت کاربران/نقش‌ها برای مدیر سامانه.
گام 2: ورود کارمندی (رمز Argon2 + TOTP)، رمزنگاری سطح فیلد، شخص و هویت، اسناد رمزنگاری‌شده، درخواست احراز هویت با بررسی کارشناس، تاریخچه وضعیت.

## اجرا (توسعه)
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
docker compose up -d                       # PostgreSQL 18 + Valkey
python scripts/gen_dev_env.py              # .env با کلیدهای تصادفی تازه (commit نشود)
set -a && source .env && set +a
python manage.py makemigrations accounts audit workflow identity business channels activity notifications complaints reports partners adminops
python manage.py migrate
python manage.py audit_install_triggers    # بعد از هر migrate
python manage.py seed_roles
python manage.py test apps                 # نیاز به PostgreSQL دارد
python manage.py create_staff --email reviewer@example.com --phone 09120000001 --role ID_REVIEWER
python manage.py runserver
# کارهای دوره‌ای (cron روزانه):
python manage.py expire_accounts && python manage.py expire_activity_ids && python manage.py close_decided_complaints && python manage.py purge_documents
```
migrationها در بسته نیستند؛ با `makemigrations` ساخته و در git ثبت شوند.

## اجرا روی ویندوز (cmd یا PowerShell)
دستورهای بالا برای لینوکس/مک‌اند (`source` و `set -a` در ویندوز وجود ندارند). در ویندوز **فقط خط‌های زیر** را یکی‌یکی کپی کنید (کامنت `#` را کپی نکنید):
```
python --version
python -m venv .venv
.venv\Scripts\python -m pip install --default-timeout=120 --retries 10 -r requirements.txt
.venv\Scripts\python scripts\gen_dev_env.py
docker compose up -d db
.venv\Scripts\python manage.py makemigrations accounts audit workflow identity business channels activity notifications complaints reports partners adminops
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py audit_install_triggers
.venv\Scripts\python manage.py seed_roles
.venv\Scripts\python manage.py test apps
```
- فایل `.env` را پروژه خودش می‌خواند؛ نیازی به `source` نیست. نیازی به فعال‌کردن venv هم نیست چون `.venv\Scripts\python` مستقیم صدا زده می‌شود.
- اگر `pip` به PyPI نمی‌رسد: از آینه‌ای که به آن دسترسی دارید استفاده کنید (`-i https://نشانی-آینه/simple`) یا روی ماشین دارای اینترنت `pip download -r requirements.txt -d wheels` بزنید، پوشه `wheels` را منتقل کنید و `.venv\Scripts\python -m pip install --no-index --find-links wheels -r requirements.txt` بزنید (پلتفرم و نسخه پایتون هر دو ماشین باید یکی باشد؛ اگر نیست، `--platform win_amd64 --python-version 3.13 --only-binary=:all:` را به `pip download` اضافه کنید).
- اگر Docker نمی‌تواند تصویر `postgres` را بگیرد، PostgreSQL را مستقیم نصب کنید و دو دستور بزنید:
  `psql -U postgres -c "CREATE ROLE dcitp LOGIN SUPERUSER PASSWORD 'dev-only-password';"` و `psql -U postgres -c "CREATE DATABASE dcitp OWNER dcitp;"`.
- برای توسعه و آزمون فقط PostgreSQL لازم است؛ Valkey و ClamAV لازم نیستند. `gunicorn` روی ویندوز اجرا نمی‌شود و فقط برای سرور لینوکسی است؛ در توسعه از `runserver` استفاده کنید.

## API (همه زیر /api/v1)
| مسیر | دسترسی | شرح |
|---|---|---|
| POST auth/otp/request، auth/otp/verify | عمومی | ورود کاربر عادی |
| POST auth/staff/login، auth/staff/mfa | عمومی | ورود کارمند: رمز، سپس TOTP |
| POST auth/refresh، auth/logout؛ GET me | کاربر | |
| GET/PUT persons/me؛ PUT persons/me/identity | کاربر | پروفایل و هویت (رمزنگاری سطح فیلد) |
| POST/GET documents (multipart) | کاربر | بارگذاری مدرک (پذیرش بر اساس بایت‌های واقعی فایل) |
| POST verifications/liveness-challenge | کاربر | کد تصادفی برای عکس/ویدیوی چهره |
| POST verifications؛ GET verifications/{id}؛ POST verifications/{id}/supplement | کاربر | درخواست احراز، پیگیری، تکمیل مدارک |
| GET staff/verifications؛ POST .../{id}/claim؛ GET .../{id}؛ POST .../{id}/decision | ID_REVIEWER + MFA | صف، ارجاع، بررسی، تصمیم |
| GET staff/documents/{id}/content | ID_REVIEWER + MFA، فقط ارجاع‌شده | مشاهده مدرک (هر مشاهده ممیزی می‌شود) |

### فاز 2
| مسیر | دسترسی | شرح |
|---|---|---|
| GET/POST businesses؛ GET/PATCH businesses/{id}؛ PUT businesses/{id}/disclosure | عضو کسب‌وکار | ثبت (فقط پس از تأیید هویت)، ویرایش، رضایت نمایش عمومی |
| GET/POST businesses/{id}/digital-accounts | مالک/مدیر | ثبت صفحه (ثبت ساده ≠ تأیید) |
| POST digital-accounts/{id}/verification، .../verification/check، digital-accounts/{id}/remove | مالک/مدیر | دستورالعمل و بررسی تأیید مالکیت |
| GET disputes، disputes/{id}؛ POST disputes/{id}/response | طرف‌های اختلاف | اختلاف مالکیت (هویت طرف مقابل نمایش داده نمی‌شود) |
| GET staff/channel-checks؛ POST staff/channel-checks/{id}/decision | ID_REVIEWER + MFA | تأیید/رد کد بیو |
| GET staff/disputes، staff/disputes/{id}؛ POST .../decision | ID_REVIEWER + MFA | رسیدگی به اختلاف مالکیت |
| GET/POST businesses/{id}/activity-id؛ POST .../activity-id/renew | مالک/مدیر | وضعیت و شرایط، صدور، تمدید |
| GET staff/activity-ids/{id}؛ POST .../status | CASE_REVIEWER/ADMIN + MFA | تعلیق، لغو، بازگرداندن با دلیل و محدوده |
| GET activity-ids/{id}، activity-ids/{id}/qr، account-links/{token} | عمومی | استعلام عمومی (فهرست سفید فیلدها) |

قواعد کلیدی: ادعا هرگز تأیید دارنده قبلی را برنمی‌دارد؛ حساب در اختلاف هرگز عمومی نمی‌شود؛ شناسه یک کسب‌وکار ثابت می‌ماند (تمدید همان را زنده می‌کند)؛ لغو برگشت‌ناپذیر است؛ پس از صدور، نام و نوع فعالیت بدون بررسی مجدد قابل تغییر نیست؛ نشانی فروشگاه پیش‌فرض نمایش داده می‌شود ولی شماره تماس و نشانی بلاگر فقط با رضایت صریح.

### فاز 3
| مسیر | دسترسی | شرح |
|---|---|---|
| POST complaints | عمومی (ناشناس یا عضو) | ثبت شکایت با شناسه فعالیت یا مشخصات صفحه؛ شماره پیگیری تصادفی |
| GET complaints/{ref} | عمومی | غیرطرف: فقط وضعیت و زمان‌ها؛ طرف‌ها: نمای کامل متناسب با نقش |
| GET complaints/mine؛ POST complaints/{ref}/response، /appeal | عضو | شکایت‌های من، پاسخ و مستندات، اعتراض |
| GET staff/complaints، staff/complaints/{id}؛ POST .../triage، /start، /request-info، /note، /decision؛ GET .../evidence/{doc}/content | CASE_REVIEWER/ADMIN + MFA، فقط ارجاع‌شده | رسیدگی |
| GET staff/appeals؛ POST staff/appeals/{id}/decision | CASE_REVIEWER/ADMIN + MFA | اعتراض (کارشناس باید غیر از رسیدگی‌کننده اولیه باشد) |
| GET notifications، notifications/unread-count؛ POST notifications/{id}/read، read-all | عضو | اعلان‌ها |
| GET admin/reports/summary، admin/audit-logs | ADMIN/AUDITOR + MFA | آمار تجمیعی (بدون داده شخصی) و ممیزی |
| GET admin/audit-logs/verify | ADMIN + MFA | راستی‌آزمایی زنجیره هش |

قواعد کلیدی فاز 3: شکایت به‌تنهایی وضعیت عمومی را عوض نمی‌کند؛ طرف گزارش‌شده فقط پس از ارزیابی کارشناس باخبر می‌شود (ضد اسپم) و هویت گزارش‌دهنده را نمی‌بیند؛ هر طرف فقط پاسخ‌ها و درخواست‌های مربوط به خودش را می‌بیند؛ یادداشت و دلیل داخلی هرگز به طرف‌ها نمی‌رسد (فقط «خلاصه تصمیم»)؛ تعلیق با کارشناس رسیدگی، لغو فقط با ADMIN؛ اقدام محدودکننده فقط با تأیید شکایت و با ثبت دلیل، عامل و شماره پرونده؛ اعتراض: یکی برای هر طرف، در مهلت ۱۴ روزه، با کارشناس تازه.

### API همکاران و مدیریت (گام 5)
| مسیر | دسترسی | شرح |
|---|---|---|
| GET partner/activity-ids/{id} | کلید همکار با `activity:read` | وضعیت شناسه و صفحات تأییدشده (بدون اطلاعات تماس و نام مالک) |
| GET partner/accounts/lookup?platform=&handle= | کلید همکار با `account:read` | آیا این صفحه تأییدشده و دارای شناسه فعال است؟ |
| GET/POST admin/api-clients؛ POST .../{id}/status، /rotate؛ GET .../{id}/usage | ADMIN + MFA | ساخت (کلید فقط یک بار نمایش)، تعلیق/ابطال، چرخش کلید، مصرف |
| GET admin/users؛ POST admin/users/{id}/status، /roles، /sessions/revoke | ADMIN + MFA | جست‌وجوی دقیق (موبایل/ایمیل، شماره ماسک‌شده)، قفل/غیرفعال‌سازی، دادن/گرفتن نقش کارمندی، خروج اجباری |

کلید همکار: `Authorization: ApiKey dcitp_<8hex>.<43 نویسه>`؛ فقط SHA-256 ذخیره می‌شود؛ خطای احراز همیشه یکسان است؛ پس از ۶۰ احراز ناموفق در دقیقه از یک IP، همان IP محدود می‌شود. سقف نرخ هر همکار در کش مشترک (Valkey) اتمیک شمارش می‌شود و هدرهای `X-RateLimit-*` برمی‌گردد. ورود کارمند جدید فقط با دستور `create_staff` (رمز و TOTP تعاملی) است؛ API فقط نقش کارمندی را به کسی می‌دهد که قبلاً اعتبارنامه کارمندی دارد. قفل یا گرفتن نقش، همه نشست‌های کاربر را فوراً باطل می‌کند.

### استقرار و عملیات
`deploy/` شامل Dockerfile، compose تولید (شبکه داخلی برای پایگاه داده/کش/ClamAV، نقش پایگاه داده زمان اجرا بدون دسترسی DDL و بدون UPDATE/DELETE روی جدول‌های فقط‌درج)، پشتیبان‌گیری رمزشده، آزمون بازیابی و cron است؛ راهنما در `deploy/README.md`. `scripts/ci.sh` آزمون، بررسی آسیب‌پذیری و لایسنس وابستگی‌ها و ساخت پنل را اجرا می‌کند.
اسکن مدارک: `DOCUMENT_SCANNER=apps.identity.scanning.ClamdScanner` (clamd؛ اگر در دسترس نباشد بارگذاری رد می‌شود). شکایت ناشناس: کپچای اثبات کار خودمیزبان (`/captcha/challenge`).

### پنل وب
پوشه `web/` (React + Vite) همه پنل‌ها را دارد؛ راهنمای اجرا و استقرار در `web/README.md` و نمونه Nginx در `web/deploy/nginx.conf` است. پنل و API باید هم‌مبدأ باشند.

## تصمیم‌های امنیتی
- OTP: HMAC، ۲ دقیقه، ۵ تلاش، یک‌بارمصرف، پاسخ بدون افشای وجود حساب؛ شمارنده تلاش‌ها خارج از تراکنش درخواست commit می‌شود.
- کارمند: رمز Argon2 + TOTP (ضد بازپخش)، قفل ۱۵ دقیقه‌ای پس از ۵ شکست، یکسان‌سازی زمان پاسخ، توکن موقت MFA که به‌عنوان access پذیرفته نمی‌شود، نشست مطلق ۸ ساعته؛ هر مسیر کارمندی نشست MFA-شده می‌خواهد.
- هویت: کد ملی، نام و نشانی با AES-256-GCM رمزنگاری می‌شوند (AAD = شناسه شخص + نام فیلد، پس جابه‌جایی بین ردیف‌ها شناسایی می‌شود)؛ یکتایی با شاخص کور HMAC؛ چرخش کلید با `FIELD_ENCRYPTION_KEYS` چندکلیدی.
- اسناد: نوع واقعی از بایت‌های ابتدایی، رمزنگاری قبل از ذخیره، نام تصادفی، ذخیره خارج از مسیر وب، بدون URL عمومی، اسکنر بدافزار (در تولید الزامی؛ `NoopScanner` فقط توسعه).
- دسترسی سطح رکورد: کاربر فقط درخواست خودش (404 برای دیگران)؛ کارشناس فقط درخواست ارجاع‌شده به خودش و نه درخواست خودش.
- هر تصمیم: دلیل ≥۱۰ نویسه، عامل، مرجع، تاریخچه وضعیت (append-only) و ممیزی زنجیره‌ای.
- ممیزی: SHA-256 زنجیره‌ای، قفل مشاوره‌ای، تریگر ضد UPDATE/DELETE. در تولید، کاربر DB برنامه روی `audit_logs` و `status_history` فقط INSERT/SELECT داشته باشد.

## هنوز پیاده‌سازی نشده (عمداً)
- آزمون درگاه پیامک با ارائه‌دهنده واقعی (آداپتر HTTP عمومی نوشته و با سرور محلی آزموده شده؛ قالب درخواست شما باید با آن بخواند). آداپتر ClamAV نوشته شده و پروتکل آن با clamd شبیه‌سازی‌شده آزموده شده، ولی با clamd واقعی و فایل EICAR آزموده نشده است.
- Passkey/WebAuthn، اعلان‌ها (notifications)، ذخیره‌ساز S3-سازگار، سیاست نگهداری و حذف مدارک.
- شخص حقوقی: رقم کنترل شناسه ملی ۱۱ رقمی و نمایندگان قانونی.
- ارسال اعلان از طریق پیامک/ایمیل (فعلاً فقط درون‌برنامه‌ای)، وب‌هوک اعلان تغییر وضعیت برای همکاران، پنل وب (React).
- تأیید خودکار صفحات شبکه‌های اجتماعی (OAuth/ربات) و روش فایل برای وب‌سایت: فقط پس از دسترسی رسمی یا طراحی SSRF-safe. فعلاً کد بیو را کارشناس بررسی می‌کند (گلوگاه عملیاتی در حجم بالا).
- سیاست‌های نهایی که باید تصمیم‌گیری شوند (عددها در settings.py موقتی‌اند): شرایط صدور شناسه، مدت اعتبار شناسه (365 روز) و تأیید حساب (180 روز)، پنجره شروع/رسیدگی اعتراض.
