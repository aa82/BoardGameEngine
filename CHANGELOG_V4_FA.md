# تغییرات نسخه V4

## Player View

- افزودن `GameRuntime.get_player_view()` به‌عنوان مرز رسمی UI.
- فیلتر پیام‌ها به عمومی + خصوصی همان بازیکن.
- جلوگیری از نمایش گزینه‌های حساس اکشن غیرمجاز.
- افزودن Presentation مستقل برای Mafia Basic و Simple Race.
- افزودن JSON Schema نسخه `1.0`.

## Mafia Basic

- حداقل ۵ و حداکثر ۱۲ بازیکن.
- توزیع متعادل تعداد مافیا.
- شناخت هم‌تیمی‌های مافیا.
- حل رأی مساوی مافیا بدون قربانی تصادفی.
- نمایش فقط مافیا/غیرمافیا به کارآگاه.
- جلوگیری از محافظت تکراری دکتر در دو شب پیاپی.
- ثبت صحیح اعضای جناح برنده.
- اعتبارسنجی هدف‌ها در Runtime حتی در صورت دورزدن UI.

## رابط گرافیکی

- نمایش دقیق بازی از دید بازیکن انتخاب‌شده.
- Mini App Preview مستقل و واکنش‌گرا.
- پشتیبانی از Telegram theme variables.
- اجزای گرافیکی عمومی: hero، role card، notice، player grid، race track، progress، private list، investigation list، result و actions.
- جداسازی کامل Player View از Admin Debug View.

## تست‌ها

- ۲۰ تست خودکار برای جریان بازی، قوانین مافیا، نشت اطلاعات، API، رابط Mini App و Debug.
