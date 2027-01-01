# نسخ فيديو — Vidversa-style video copier

## العربية

موقع بياخد فيديو واحد ويطلع منه نسخ كتير، كل نسخة مختلفة شوية عن التانية: بداية ونهاية مختلفة، سرعة 0.97–1.03 والصوت معاها من غير ما النبرة تتغير، زوم وإزاحة في الكادر، حرارة وتباين وتشبع في اللون، وتطبيع للصوت مع ميل بسيط في الباس والتريبل.

الفيديو يدخل بطريقتين: رفع من الجهاز، أو لينك (بيتحمّل بـ yt-dlp على سيرفر الرندر، مش على جهازك).

**إزاي بيشتغل**

- الصفحة على Vercel: بتاخد الفيديو أو اللينك، وبتقسم الرفع لأجزاء صغيرة وتوديها GitHub.
- GitHub Actions بيشغّل ffmpeg ويعمل النسخ (Vercel مش بينفع لتشغيل طويل).
- النسخ بتتنشر في GitHub Releases، والصفحة بتعرض روابط التنزيل.
- مع كل مجموعة بيطلع `report.txt` و`report.json` فيهم كل قيمة استخدمت في كل نسخة.

الأصل بيتقرأ بس ومش بيتعدل. كل مهمة بتشيل الفرع بتاعها بعد ما تخلص.

**المتغيرات على Vercel**

| الاسم | إيه ده |
| --- | --- |
| `GH_TOKEN` | توكن GitHub بصلاحية repo + workflow |
| `GH_OWNER` | صاحب المستودع |
| `GH_REPO` | اسم المستودع |
| `APP_PASSWORD` | اختياري: كلمة سر للصفحة |

اختياري على GitHub: `YT_COOKIES_B64` (كوكيز يوتيوب بترميز base64) لو تحميل اللينكات محتاج تسجيل دخول.

**تشغيل محلي**

```bash
npm i -g vercel
vercel dev
```

## English

A one-page web app that takes a single video and produces many different copies. Each copy gets its own start point, end trim, speed (0.97–1.03, audio pitch preserved), small zoom and crop shift, colour temperature/contrast/saturation, and loudness normalisation with a light bass/treble tilt.

Input is either an upload from the device or a pasted link (fetched with yt-dlp on the render runner, never on the device).

**How it works**

- The Vercel page takes the upload in small chunks and writes them to GitHub; links are dispatched straight to the workflow.
- GitHub Actions runs ffmpeg and renders the copies, because Vercel cannot host long jobs.
- Copies are published to GitHub Releases and the page lists the download links.
- Every job writes `report.txt` and `report.json` with the exact values used per copy.

The original file is only read, never modified, and each job deletes its own branch when it finishes.

**Environment (Vercel)**

| Name | What it is |
| --- | --- |
| `GH_TOKEN` | GitHub token with repo + workflow scope |
| `GH_OWNER` | Repository owner |
| `GH_REPO` | Repository name |
| `APP_PASSWORD` | Optional page passcode |

Optional GitHub secret: `YT_COOKIES_B64` (base64-encoded YouTube cookies) when a link needs a signed-in session.

**Run locally**

```bash
npm i -g vercel
vercel dev
```

MIT licence — see `LICENSE`.
