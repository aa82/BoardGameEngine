# تغییرات V11.4 — SET Submit Hotfix

- دکمه «ثبت SET» به Event Delegation سراسری منتقل شد تا بعد از Re-render شدن Player View، Listener آن از بین نرود.
- وضعیت ارسال تکراری مسدود شد (`data-submitting`).
- هنگام ارسال، دکمه وضعیت «در حال ثبت…» می‌گیرد.
- سه کارت انتخاب‌شده قبل از ارسال Snapshot می‌شوند.
- پیام خطای واقعی سرور در همان لحظه نمایش داده می‌شود.
- بعد از ثبت موفق، Selection پاک می‌شود.
- رفتار انتخاب کارت و `table_revision` حفظ شده است.

آزمون‌ها: 74 تست موفق و JavaScript syntax check موفق.
