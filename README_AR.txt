إعداد Railway:
1) ارفع محتويات هذا المجلد إلى جذر GitHub.
2) Build Command: pip install -r requirements.txt
3) Start Command: python -u main.py
4) Variables: BOT_TOKEN و ADMIN_ID. اختيارياً CHANNEL_USERNAME و YOUR_USERNAME و BOT_NAME و DATA_DIR.
5) للحفظ الدائم اربط Railway Volume واجعل DATA_DIR مساره.

مهم: هذا الإصدار يدير حسابات وخطط وسجلات سيرفرات ويحفظ ملفات PY/ZIP/PHP فقط. لا ينفذ الملفات ولا يخصص موارد RAM/CPU فعلية. تشغيل ملفات المستخدمين يحتاج بيئات منفصلة معزولة، وليس نفس خدمة البوت. لا تضع التوكن في GitHub؛ ألغِ أي توكن سبق كشفه.
